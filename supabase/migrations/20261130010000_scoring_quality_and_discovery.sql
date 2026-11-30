-- =============================================================================
-- AI Tech Radar · Scoring accuracy + cost filter + source quotas + growth speed
-- Backward compatible with the currently deployed app code: apply this FIRST,
-- then deploy the new app code.
-- =============================================================================
begin;

-- ---------------------------------------------------------------------------
-- 1. New columns on radar_items
-- ---------------------------------------------------------------------------
alter table public.radar_items
  add column if not exists jev_evaluation_source text not null default 'pending',   -- official | heuristic | pending
  add column if not exists signal_bonus_applied boolean not null default false,    -- cross-platform +8 given once
  add column if not exists growth_per_hour double precision not null default 0,    -- heat gained per hour since last scan
  add column if not exists rising_score double precision not null default 0,       -- growth relative to size (favours small projects)
  add column if not exists growth_updated_at bigint not null default 0;

-- Existing official scores keep their status; rows that already got the bonus are marked.
update public.radar_items set jev_evaluation_source = 'official' where jev_evaluated = 1 and jev_evaluation_source = 'pending';
update public.radar_items set signal_bonus_applied = true where jsonb_array_length(sources_merged) > 1;

-- Repair rows hit by the zero-score bug (0 -> 62.5 / hype 0 -> 18) or silently stored
-- keyword-fallback scores (hype exactly 15): queue them for a fresh official review.
update public.radar_items
set jev_evaluated = 0, jev_evaluation_source = 'pending'
where jev_evaluated = 1
  and (jev_score = 62.5 or jev_hype_prob = 18.0 or (jev_hype_prob = 15.0 and jev_score between 45 and 95));

create index if not exists idx_radar_items_rising on public.radar_items (growth_updated_at desc, rising_score desc) where rising_score > 0;

-- ---------------------------------------------------------------------------
-- 2. Heat snapshots (one row per item per scan) for growth speed
-- ---------------------------------------------------------------------------
create table if not exists public.radar_metric_snapshots (
  item_id text not null references public.radar_items(id) on delete cascade,
  captured_at bigint not null,
  heat double precision not null default 0,
  metrics jsonb not null default '{}'::jsonb,
  primary key (item_id, captured_at)
);
create index if not exists idx_radar_snapshots_captured on public.radar_metric_snapshots (captured_at);

alter table public.radar_metric_snapshots enable row level security;
revoke all on public.radar_metric_snapshots from anon;
grant select, insert, update, delete on public.radar_metric_snapshots to authenticated;
drop policy if exists radar_admin_all_snapshots on public.radar_metric_snapshots;
create policy radar_admin_all_snapshots on public.radar_metric_snapshots
  as permissive for all to authenticated using (is_radar_admin()) with check (is_radar_admin());
drop policy if exists service_role_all_snapshots on public.radar_metric_snapshots;
create policy service_role_all_snapshots on public.radar_metric_snapshots
  as permissive for all to service_role using (true) with check (true);

-- ---------------------------------------------------------------------------
-- 3. Helpers
-- ---------------------------------------------------------------------------
create or replace function public.radar_platform(p_source text)
returns text language sql immutable set search_path to 'public' as $$
  select case when p_source in ('x', 'x_home', 'x_search') then 'x' else coalesce(p_source, '') end;
$$;

-- "Heat" = the main popularity number of an item (stars / likes / points / score), safely parsed.
create or replace function public.radar_metric_heat(p_metrics jsonb)
returns double precision language sql immutable set search_path to 'public' as $$
  select coalesce(max((m.value #>> '{}')::double precision), 0)
  from jsonb_each(case when jsonb_typeof(p_metrics) = 'object' then p_metrics else '{}'::jsonb end) as m
  where m.key in ('stars', 'likes', 'points', 'score') and jsonb_typeof(m.value) = 'number';
$$;

-- ---------------------------------------------------------------------------
-- 4. radar_upsert_items: bonus once per item + snapshots + growth speed
-- ---------------------------------------------------------------------------
create or replace function public.radar_upsert_items(p_items jsonb)
returns jsonb language plpgsql set search_path to 'public' as $function$
declare
    v_now bigint := extract(epoch from now())::bigint;
    v_inserted integer := 0;
    v_new_ids text[] := array[]::text[];
    v_it jsonb;
    v_id text;
    v_ckey text;
    v_badge text;
    v_src text;
    v_existing public.radar_items%rowtype;
    v_merged_sources jsonb;
    v_links jsonb;
    v_lk jsonb;
    v_metrics jsonb;
    v_mk text;
    v_mv jsonb;
    v_new_sig double precision;
    v_bonus boolean;
    v_target_id text;
    v_heat double precision;
    v_prev_heat double precision;
    v_prev_at bigint;
    v_hours double precision;
    v_gph double precision;
begin
    if p_items is null or jsonb_typeof(p_items) <> 'array' then
        return jsonb_build_object('inserted', 0, 'new_ids', '[]'::jsonb);
    end if;

    for v_it in select value from jsonb_array_elements(p_items) loop
        v_id := coalesce(v_it->>'id', '');
        if v_id = '' then
            continue;
        end if;
        v_ckey := coalesce(nullif(v_it->>'canonical_key', ''), v_id);
        v_src := coalesce(v_it->>'source', 'unknown');
        v_badge := coalesce(nullif(v_it->>'source_badge', ''), v_src);

        select * into v_existing
        from public.radar_items
        where id = v_id or canonical_key = v_ckey
        order by (id = v_id) desc
        limit 1;

        if found then
            v_target_id := v_existing.id;

            select coalesce(jsonb_agg(distinct elem), '[]'::jsonb)
            into v_merged_sources
            from (
                select jsonb_array_elements_text(coalesce(v_existing.sources_merged, '[]'::jsonb)) as elem
                union select v_existing.source_badge
                union select v_badge
            ) s
            where elem is not null and elem <> '';

            v_links := coalesce(v_existing.project_links, '[]'::jsonb);
            if jsonb_typeof(v_it->'project_links') = 'array' then
                for v_lk in select value from jsonb_array_elements(v_it->'project_links') loop
                    if coalesce(v_lk->>'url', '') <> '' and not exists (
                        select 1 from jsonb_array_elements(v_links) e where e->>'url' = v_lk->>'url'
                    ) then
                        v_links := v_links || jsonb_build_array(v_lk);
                    end if;
                end loop;
            end if;

            -- Cross-platform bonus: +8 exactly once, only when a DIFFERENT platform reports the same project.
            v_bonus := v_existing.signal_bonus_applied;
            v_new_sig := greatest(
                coalesce(v_existing.signal_score, 0.0),
                coalesce((v_it->>'signal_score')::double precision, 0.0)
            );
            if not v_bonus and public.radar_platform(v_src) <> public.radar_platform(v_existing.source) then
                v_new_sig := least(100.0, v_new_sig + 8.0);
                v_bonus := true;
            end if;

            v_metrics := coalesce(v_existing.metrics, '{}'::jsonb);
            if jsonb_typeof(v_it->'metrics') = 'object' then
                for v_mk, v_mv in select key, value from jsonb_each(v_it->'metrics') loop
                    if jsonb_typeof(v_mv) = 'number' and jsonb_typeof(v_metrics->v_mk) = 'number' then
                        if (v_mv::text)::double precision > (v_metrics->>v_mk)::double precision then
                            v_metrics := jsonb_set(v_metrics, array[v_mk], v_mv, true);
                        end if;
                    elsif v_mv is not null and v_mv <> 'null'::jsonb and v_mv <> '""'::jsonb and not (v_metrics ? v_mk) then
                        v_metrics := jsonb_set(v_metrics, array[v_mk], v_mv, true);
                    end if;
                end loop;
            end if;

            update public.radar_items
            set sources_merged = v_merged_sources,
                project_links = v_links,
                video_url = coalesce(nullif(v_existing.video_url, ''), coalesce(v_it->>'video_url', '')),
                image_url = coalesce(nullif(v_existing.image_url, ''), coalesce(v_it->>'image_url', '')),
                metrics = v_metrics,
                signal_score = round(v_new_sig::numeric, 2)::double precision,
                signal_bonus_applied = v_bonus
            where id = v_existing.id;
        else
            v_target_id := v_id;
            insert into public.radar_items (
                id, canonical_key, source, source_badge, sources_merged,
                author, author_handle, author_followers,
                raw_title, raw_text, zh_title, zh_highlights,
                original_url, project_links, video_url, image_url,
                metrics, signal_score, jev_category, jev_playability,
                jev_score, jev_hype_prob, jev_evaluated, jev_evaluation_source, zh_translated,
                starred, created_at_ts, discovered_at
            ) values (
                v_id, v_ckey, v_src, v_badge, jsonb_build_array(v_badge),
                coalesce(v_it->>'author', ''),
                coalesce(v_it->>'author_handle', ''),
                coalesce((v_it->>'author_followers')::bigint, 0),
                coalesce(v_it->>'raw_title', ''),
                coalesce(v_it->>'raw_text', ''),
                coalesce(v_it->>'zh_title', ''),
                case when jsonb_typeof(v_it->'zh_highlights') = 'array' then v_it->'zh_highlights' else '[]'::jsonb end,
                coalesce(v_it->>'original_url', ''),
                case when jsonb_typeof(v_it->'project_links') = 'array' then v_it->'project_links' else '[]'::jsonb end,
                coalesce(v_it->>'video_url', ''),
                coalesce(v_it->>'image_url', ''),
                case when jsonb_typeof(v_it->'metrics') = 'object' then v_it->'metrics' else '{}'::jsonb end,
                round(coalesce((v_it->>'signal_score')::numeric, 0.0), 2)::double precision,
                'PENDING', 'PENDING', 0.0, 0.0, 0, 'pending', 0,
                0,
                coalesce(nullif((v_it->>'created_at_ts')::bigint, 0), v_now),
                v_now
            );
            v_inserted := v_inserted + 1;
            v_new_ids := array_append(v_new_ids, v_id);
        end if;

        -- Heat snapshot + growth speed (only when this scan carried popularity numbers).
        v_heat := public.radar_metric_heat(v_it->'metrics');
        if v_heat > 0 then
            select s.heat, s.captured_at into v_prev_heat, v_prev_at
            from public.radar_metric_snapshots s
            where s.item_id = v_target_id and s.captured_at < v_now
            order by s.captured_at desc
            limit 1;

            insert into public.radar_metric_snapshots (item_id, captured_at, heat, metrics)
            values (v_target_id, v_now, v_heat, v_it->'metrics')
            on conflict (item_id, captured_at) do update
              set heat = greatest(public.radar_metric_snapshots.heat, excluded.heat);

            if v_prev_at is not null then
                v_hours := (v_now - v_prev_at) / 3600.0;
                if v_hours >= 0.25 and v_heat >= v_prev_heat then
                    v_gph := (v_heat - v_prev_heat) / v_hours;
                    update public.radar_items
                    set growth_per_hour = round(v_gph::numeric, 2)::double precision,
                        rising_score = round((v_gph / sqrt(v_prev_heat + 25.0) * 10.0)::numeric, 3)::double precision,
                        growth_updated_at = v_now
                    where id = v_target_id;
                end if;
            end if;
        end if;
    end loop;

    -- Keep snapshots small: 14 days of history is plenty for growth speed.
    delete from public.radar_metric_snapshots where captured_at < v_now - 14 * 86400;

    return jsonb_build_object('inserted', v_inserted, 'new_ids', to_jsonb(v_new_ids));
end;
$function$;

-- ---------------------------------------------------------------------------
-- 5. radar_bulk_update_jev: official vs heuristic
--    Old app code sends no evaluation_source -> treated as official (unchanged behaviour).
-- ---------------------------------------------------------------------------
create or replace function public.radar_bulk_update_jev(p_evals jsonb)
returns integer language plpgsql set search_path to 'public' as $function$
declare
    v_updated integer := 0;
begin
    if p_evals is null or jsonb_typeof(p_evals) <> 'array' or jsonb_array_length(p_evals) = 0 then
        return 0;
    end if;

    with incoming as (
        select
            coalesce(elem->>'id', '') as id,
            coalesce(nullif(elem->>'category', ''), 'WILD_PROJECT') as jev_category,
            coalesce(nullif(elem->>'playability', ''), 'DEMO_PAPER') as jev_playability,
            round(coalesce((elem->>'score')::numeric, 0.0), 1)::double precision as jev_score,
            round(coalesce((elem->>'hype_prob')::numeric, 0.0), 1)::double precision as jev_hype_prob,
            case when coalesce(elem->>'evaluation_source', 'official') = 'heuristic' then 'heuristic' else 'official' end as src
        from jsonb_array_elements(p_evals) as elem
        where coalesce(elem->>'id', '') <> ''
    )
    update public.radar_items t
    set jev_category = i.jev_category,
        jev_playability = i.jev_playability,
        jev_score = i.jev_score,
        jev_hype_prob = i.jev_hype_prob,
        jev_evaluated = case when i.src = 'official' then 1 else 0 end,
        jev_evaluation_source = i.src
    from incoming i
    where t.id = i.id
      -- never downgrade an existing official score with a fallback guess
      and not (i.src = 'heuristic' and t.jev_evaluation_source = 'official');

    get diagnostics v_updated = row_count;
    return v_updated;
end;
$function$;

-- ---------------------------------------------------------------------------
-- 6. radar_get_unevaluated_top: skip low-signal / stale items, quota by source yield
-- ---------------------------------------------------------------------------
drop function if exists public.radar_get_unevaluated_top(integer, text[], text[]);
create function public.radar_get_unevaluated_top(
    p_limit integer default 28,
    p_sources text[] default null,
    p_priority_ids text[] default null,
    p_min_signal double precision default 55,
    p_max_age_hours integer default 72
)
returns setof public.radar_items language plpgsql stable set search_path to 'public' as $function$
declare
    v_fresh_cutoff bigint := extract(epoch from now())::bigint - 86400;
    v_age_cutoff bigint := extract(epoch from now())::bigint - greatest(1, coalesce(p_max_age_hours, 72))::bigint * 3600;
    v_expanded text[] := array[]::text[];
    v_s text;
    v_safe_limit integer := greatest(1, least(100, coalesce(p_limit, 28)));
begin
    if p_sources is not null then
        foreach v_s in array p_sources loop
            if v_s = 'x' then
                v_expanded := v_expanded || array['x_home', 'x_search'];
            elsif v_s is not null and btrim(v_s) <> '' then
                v_expanded := array_append(v_expanded, btrim(v_s));
            end if;
        end loop;
    end if;

    return query
    select (q.rec).*
    from (
        select r as rec,
               case when cardinality(v_expanded) > 0 then
                   (case when r.source = any(v_expanded) then 0 else 1 end)
               else 0 end as src_tier,
               case when p_priority_ids is not null and cardinality(p_priority_ids) > 0 then
                   (case when r.id = any(p_priority_ids) then 0
                         when r.discovered_at >= v_fresh_cutoff then 1 else 2 end)
               else
                   (case when r.discovered_at >= v_fresh_cutoff then 0 else 1 end)
               end as prio_tier,
               -- Round-robin by source; higher-yield sources get more seats per round
               -- (measured 11-30: HN 18%, GitHub 16%, X search 13%, Reddit 11%, X home 10%).
               floor((row_number() over (
                   partition by r.source
                   order by r.signal_score desc, r.created_at_ts desc
               ) - 1)::double precision / (case r.source
                   when 'hackernews' then 4 when 'github' then 4
                   when 'x_search' then 3 when 'reddit' then 3
                   else 2 end))::integer as ch_wave,
               r.signal_score as sig,
               r.created_at_ts as cts
        from public.radar_items r
        where r.jev_evaluated = 0
          and r.signal_score >= coalesce(p_min_signal, 55)
          and r.discovered_at >= v_age_cutoff
    ) q
    order by q.src_tier asc, q.prio_tier asc, q.ch_wave asc, q.sig desc, q.cts desc
    limit v_safe_limit;
end;
$function$;

-- ---------------------------------------------------------------------------
-- 7. radar_query_items: hide low-signal unscored items by default + "rising" sort
-- ---------------------------------------------------------------------------
drop function if exists public.radar_query_items(text, text, text, boolean, boolean, boolean, text, text, integer, integer, integer);
create function public.radar_query_items(
    p_source text default 'all',
    p_category text default 'all',
    p_playability text default 'all',
    p_has_video boolean default false,
    p_starred_only boolean default false,
    p_include_noise boolean default false,
    p_q text default '',
    p_sort text default 'combo',
    p_hours integer default 0,
    p_page integer default 1,
    p_page_size integer default 10,
    p_min_signal double precision default 55
)
returns jsonb language plpgsql stable set search_path to 'public' as $function$
declare
    v_now bigint := extract(epoch from now())::bigint;
    v_cutoff bigint := case when coalesce(p_hours, 0) > 0 then v_now - (p_hours::bigint * 3600) else 0 end;
    v_min_sig double precision := coalesce(p_min_signal, 55);
    v_sources text[] := array[]::text[];
    v_tok text;
    v_q_clean text := btrim(coalesce(p_q, ''));
    v_q_esc text := '';
    v_total integer := 0;
    v_page_size integer := greatest(1, least(100, coalesce(p_page_size, 10)));
    v_total_pages integer := 1;
    v_page integer := 1;
    v_offset integer := 0;
    v_items jsonb := '[]'::jsonb;
    v_cnt_x integer := 0;
    v_cnt_hf integer := 0;
    v_cnt_gh integer := 0;
    v_cnt_rd integer := 0;
    v_cnt_hn integer := 0;
    v_cnt_star integer := 0;
begin
    if coalesce(p_source, 'all') <> 'all' and btrim(p_source) <> '' then
        foreach v_tok in array string_to_array(p_source, ',') loop
            v_tok := btrim(v_tok);
            if v_tok = 'x' then
                v_sources := v_sources || array['x_home', 'x_search'];
            elsif v_tok <> '' then
                v_sources := array_append(v_sources, v_tok);
            end if;
        end loop;
    end if;

    if v_q_clean <> '' then
        v_q_esc := '%' || replace(replace(replace(v_q_clean, '\', '\\'), '%', '\%'), '_', '\_') || '%';
    end if;

    select count(*)::integer into v_total
    from public.radar_items r
    where (p_include_noise or p_starred_only or (
              r.jev_category <> 'NOISE'
              and (r.jev_evaluated = 0 or r.jev_hype_prob < 75.0)
              and (r.jev_evaluated = 1 or r.signal_score >= v_min_sig)))
      and (v_cutoff = 0 or p_starred_only or r.created_at_ts >= v_cutoff)
      and (cardinality(v_sources) = 0 or r.source = any(v_sources))
      and (coalesce(p_category, 'all') = 'all' or r.jev_category = p_category)
      and (coalesce(p_playability, 'all') = 'all' or r.jev_playability = p_playability)
      and (not coalesce(p_has_video, false) or r.video_url <> '')
      and (not coalesce(p_starred_only, false) or r.starred = 1)
      and (coalesce(p_sort, 'combo') <> 'rising' or (r.rising_score > 0 and r.growth_updated_at >= v_now - 48 * 3600))
      and (
          v_q_esc = ''
          or r.zh_title ilike v_q_esc escape '\'
          or r.raw_title ilike v_q_esc escape '\'
          or r.raw_text ilike v_q_esc escape '\'
          or (r.zh_highlights::text) ilike v_q_esc escape '\'
          or r.author_handle ilike v_q_esc escape '\'
      );
    v_total_pages := greatest(1, (v_total + v_page_size - 1) / v_page_size);
    v_page := least(greatest(1, coalesce(p_page, 1)), v_total_pages);
    v_offset := (v_page - 1) * v_page_size;

    select coalesce(jsonb_agg(to_jsonb(sub)), '[]'::jsonb)
    into v_items
    from (
        select r.*
        from public.radar_items r
        where (p_include_noise or p_starred_only or (
                  r.jev_category <> 'NOISE'
                  and (r.jev_evaluated = 0 or r.jev_hype_prob < 75.0)
                  and (r.jev_evaluated = 1 or r.signal_score >= v_min_sig)))
          and (v_cutoff = 0 or p_starred_only or r.created_at_ts >= v_cutoff)
          and (cardinality(v_sources) = 0 or r.source = any(v_sources))
          and (coalesce(p_category, 'all') = 'all' or r.jev_category = p_category)
          and (coalesce(p_playability, 'all') = 'all' or r.jev_playability = p_playability)
          and (not coalesce(p_has_video, false) or r.video_url <> '')
          and (not coalesce(p_starred_only, false) or r.starred = 1)
          and (coalesce(p_sort, 'combo') <> 'rising' or (r.rising_score > 0 and r.growth_updated_at >= v_now - 48 * 3600))
          and (
              v_q_esc = ''
              or r.zh_title ilike v_q_esc escape '\'
              or r.raw_title ilike v_q_esc escape '\'
              or r.raw_text ilike v_q_esc escape '\'
              or (r.zh_highlights::text) ilike v_q_esc escape '\'
              or r.author_handle ilike v_q_esc escape '\'
          )
        order by
            case when p_sort = 'rising' then r.rising_score end desc nulls last,
            case when p_sort = 'rising' then r.growth_per_hour end desc nulls last,

            case when p_sort = 'latest' then r.created_at_ts end desc nulls last,
            case when p_sort = 'latest' then r.jev_score end desc nulls last,

            case when p_sort = 'views' then coalesce((r.metrics->>'views')::bigint, 0) end desc nulls last,
            case when p_sort = 'views' then r.signal_score end desc nulls last,
            case when p_sort = 'views' then r.jev_score end desc nulls last,

            case when p_sort = 'bookmarks' then r.signal_score end desc nulls last,
            case when p_sort = 'bookmarks' then r.jev_score end desc nulls last,

            case when p_sort = 'score' then r.jev_evaluated end desc nulls last,
            case when p_sort = 'score' then r.jev_score end desc nulls last,
            case when p_sort = 'score' then r.signal_score end desc nulls last,
            case when p_sort = 'score' then r.created_at_ts end desc nulls last,

            case when p_sort not in ('rising', 'latest', 'views', 'bookmarks', 'score') then r.jev_evaluated end desc nulls last,
            case when p_sort not in ('rising', 'latest', 'views', 'bookmarks', 'score') then (
                case when r.jev_evaluated = 1 then (
                    r.jev_score * 0.55 + r.signal_score * 0.45
                    + (case when r.jev_playability = 'READY_NOW' then 6.0 when r.jev_playability = 'WAITLIST_HYPE' then -10.0 else 0.0 end)
                    - greatest(0.0, (r.jev_hype_prob - 45.0) * 0.35)
                ) else r.signal_score * 0.80 end
            ) end desc nulls last,
            case when p_sort not in ('rising', 'latest', 'views', 'bookmarks', 'score') then r.created_at_ts end desc nulls last,
            r.id desc
        limit v_page_size offset v_offset
    ) sub;

    select
        coalesce(sum(case when source in ('x_home', 'x_search') then 1 else 0 end), 0)::integer,
        coalesce(sum(case when source = 'huggingface' then 1 else 0 end), 0)::integer,
        coalesce(sum(case when source = 'github' then 1 else 0 end), 0)::integer,
        coalesce(sum(case when source = 'reddit' then 1 else 0 end), 0)::integer,
        coalesce(sum(case when source = 'hackernews' then 1 else 0 end), 0)::integer
    into v_cnt_x, v_cnt_hf, v_cnt_gh, v_cnt_rd, v_cnt_hn
    from public.radar_items
    where jev_category <> 'NOISE'
      and (jev_evaluated = 0 or jev_hype_prob < 75.0)
      and (jev_evaluated = 1 or signal_score >= v_min_sig)
      and (v_cutoff = 0 or created_at_ts >= v_cutoff);

    select count(*)::integer into v_cnt_star from public.radar_items where starred = 1;

    return jsonb_build_object(
        'items', v_items,
        'total', v_total,
        'page', v_page,
        'page_size', v_page_size,
        'total_pages', v_total_pages,
        'source_counts', jsonb_build_object(
            'x', v_cnt_x, 'huggingface', v_cnt_hf, 'github', v_cnt_gh,
            'reddit', v_cnt_rd, 'hackernews', v_cnt_hn, 'starred', v_cnt_star
        )
    );
end;
$function$;

-- ---------------------------------------------------------------------------
-- 8. Execute grants (explicit; anon may only read)
-- ---------------------------------------------------------------------------
revoke all on function public.radar_query_items(text, text, text, boolean, boolean, boolean, text, text, integer, integer, integer, double precision) from public;
grant execute on function public.radar_query_items(text, text, text, boolean, boolean, boolean, text, text, integer, integer, integer, double precision) to anon, authenticated, service_role;

revoke all on function public.radar_get_unevaluated_top(integer, text[], text[], double precision, integer) from public, anon;
grant execute on function public.radar_get_unevaluated_top(integer, text[], text[], double precision, integer) to authenticated, service_role;

revoke all on function public.radar_bulk_update_jev(jsonb) from public, anon;
grant execute on function public.radar_bulk_update_jev(jsonb) to authenticated, service_role;

revoke all on function public.radar_upsert_items(jsonb) from public, anon;
grant execute on function public.radar_upsert_items(jsonb) to authenticated, service_role;

grant execute on function public.radar_platform(text) to anon, authenticated, service_role;
grant execute on function public.radar_metric_heat(jsonb) to anon, authenticated, service_role;

-- ---------------------------------------------------------------------------
-- 9. SELF-CHECK: exercise the new behaviour on a throwaway row, then remove it.
--    Any failed check raises an error and the WHOLE upgrade is rolled back.
-- ---------------------------------------------------------------------------
do $selfcheck$
declare
    v_now bigint := extract(epoch from now())::bigint;
    v_res jsonb;
    v_row public.radar_items%rowtype;
    v_val text;
begin
    v_res := public.radar_upsert_items('[{"id":"selfcheck:new","canonical_key":"selfcheck:new","source":"github","source_badge":"GitHub","signal_score":60,"metrics":{"stars":50}}]'::jsonb);
    if (v_res->>'inserted')::int <> 1 then raise exception 'SELF-CHECK upsert insert failed: %', v_res; end if;

    -- growth speed: pretend the first snapshot was taken 2 hours ago, stars 50 -> 90 => 20/hour
    update public.radar_metric_snapshots set captured_at = v_now - 7200 where item_id = 'selfcheck:new';
    perform public.radar_upsert_items('[{"id":"selfcheck:new","canonical_key":"selfcheck:new","source":"github","source_badge":"GitHub","signal_score":60,"metrics":{"stars":90}}]'::jsonb);
    select * into v_row from public.radar_items where id = 'selfcheck:new';
    if v_row.growth_per_hour <> 20 or v_row.rising_score <= 0 then
        raise exception 'SELF-CHECK growth failed: gph=% rising=%', v_row.growth_per_hour, v_row.rising_score;
    end if;
    if (public.radar_query_items(p_sort => 'rising', p_min_signal => 0) -> 'items' -> 0 ->> 'id') is distinct from 'selfcheck:new' then
        raise exception 'SELF-CHECK rising sort failed';
    end if;

    -- cross-platform bonus exactly once (60 -> 68, never 76/84)
    perform public.radar_upsert_items('[{"id":"selfcheck:hf","canonical_key":"selfcheck:new","source":"huggingface","source_badge":"HF","signal_score":60}]'::jsonb);
    perform public.radar_upsert_items('[{"id":"selfcheck:hf","canonical_key":"selfcheck:new","source":"huggingface","source_badge":"HF","signal_score":60}]'::jsonb);
    perform public.radar_upsert_items('[{"id":"selfcheck:x","canonical_key":"selfcheck:new","source":"x_home","source_badge":"X","signal_score":60}]'::jsonb);
    select signal_score::text into v_val from public.radar_items where id = 'selfcheck:new';
    if v_val <> '68' then raise exception 'SELF-CHECK bonus failed: signal=%', v_val; end if;

    -- heuristic stays retryable; official 0 stays 0; heuristic never overwrites official
    perform public.radar_bulk_update_jev('[{"id":"selfcheck:new","category":"AGENT_TOOL","playability":"READY_NOW","score":50,"hype_prob":15,"evaluation_source":"heuristic"}]'::jsonb);
    select jev_evaluated || '/' || jev_evaluation_source into v_val from public.radar_items where id = 'selfcheck:new';
    if v_val <> '0/heuristic' then raise exception 'SELF-CHECK heuristic failed: %', v_val; end if;
    if not exists (select 1 from public.radar_get_unevaluated_top(100, null, array['selfcheck:new']) where id = 'selfcheck:new') then
        raise exception 'SELF-CHECK heuristic item not queued for retry';
    end if;
    perform public.radar_bulk_update_jev('[{"id":"selfcheck:new","category":"AGENT_TOOL","playability":"READY_NOW","score":0,"hype_prob":0}]'::jsonb);
    select jev_evaluated || '/' || jev_evaluation_source || '/' || jev_score into v_val from public.radar_items where id = 'selfcheck:new';
    if v_val <> '1/official/0' then raise exception 'SELF-CHECK official failed: %', v_val; end if;
    perform public.radar_bulk_update_jev('[{"id":"selfcheck:new","category":"NOISE","playability":"DEMO_PAPER","score":90,"hype_prob":15,"evaluation_source":"heuristic"}]'::jsonb);
    select jev_category into v_val from public.radar_items where id = 'selfcheck:new';
    if v_val <> 'AGENT_TOOL' then raise exception 'SELF-CHECK heuristic overwrote official'; end if;

    -- cost filter + permissions
    if exists (select 1 from public.radar_get_unevaluated_top(100, null, null) where signal_score < 55) then
        raise exception 'SELF-CHECK low-signal item reached the judging queue';
    end if;
    if has_function_privilege('anon', 'public.radar_upsert_items(jsonb)', 'execute')
       or has_function_privilege('anon', 'public.radar_bulk_update_jev(jsonb)', 'execute')
       or not has_function_privilege('anon', 'public.radar_query_items(text,text,text,boolean,boolean,boolean,text,text,integer,integer,integer,double precision)', 'execute') then
        raise exception 'SELF-CHECK grants wrong';
    end if;

    delete from public.radar_items where id like 'selfcheck:%';
    raise notice 'SELF-CHECK passed';
end
$selfcheck$;

notify pgrst, 'reload schema';
commit;
