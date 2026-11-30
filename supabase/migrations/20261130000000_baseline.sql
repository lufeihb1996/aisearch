-- =============================================================================
-- AI Tech Radar · BASELINE (snapshot of production on 2026-11-30)
-- Project: gouakbpzpvhuazwscqsl (Tokyo)
-- Already applied in production. Kept for history / rebuilding a fresh project.
-- =============================================================================

create table if not exists public.radar_items (
  id text primary key,
  canonical_key text not null,
  source text not null,
  source_badge text not null,
  sources_merged jsonb not null default '[]'::jsonb,
  author text not null default '',
  author_handle text not null default '',
  author_followers bigint not null default 0,
  raw_title text not null default '',
  raw_text text not null default '',
  zh_title text not null default '',
  zh_highlights jsonb not null default '[]'::jsonb,
  original_url text not null default '',
  project_links jsonb not null default '[]'::jsonb,
  video_url text not null default '',
  image_url text not null default '',
  metrics jsonb not null default '{}'::jsonb,
  signal_score double precision not null default 0.0,
  jev_category text not null default 'PENDING',
  jev_playability text not null default 'PENDING',
  jev_score double precision not null default 0.0,
  jev_hype_prob double precision not null default 0.0,
  jev_evaluated integer not null default 0,
  zh_translated integer not null default 0,
  starred integer not null default 0,
  created_at_ts bigint not null default 0,
  discovered_at bigint not null
);

create table if not exists public.radar_settings (
  key text primary key,
  value text not null default '',
  updated_at timestamptz not null default now()
);

create index if not exists idx_radar_items_canonical on public.radar_items using btree (canonical_key);
create index if not exists idx_radar_items_jev_rank on public.radar_items using btree (jev_evaluated desc, jev_score desc, signal_score desc, created_at_ts desc);
create index if not exists idx_radar_items_source_created on public.radar_items using btree (source, created_at_ts desc);
create index if not exists idx_radar_items_uneval_queue on public.radar_items using btree (discovered_at desc, signal_score desc, created_at_ts desc) where (jev_evaluated = 0);
create index if not exists idx_radar_items_starred on public.radar_items using btree (created_at_ts desc) where (starred = 1);
create index if not exists idx_radar_items_views on public.radar_items using btree (coalesce(((metrics ->> 'views'))::bigint, 0) desc);

alter table public.radar_items enable row level security;
alter table public.radar_settings enable row level security;

-- Table grants (production state)
grant select on public.radar_items to anon;
grant select, insert, update, delete on public.radar_items to authenticated;
grant select, insert, update, delete on public.radar_settings to authenticated;

-- RLS policies (production state)
create policy public_read_radar_items on public.radar_items as permissive for select to anon, authenticated using (true);
create policy radar_admin_write_radar_items on public.radar_items as permissive for all to authenticated using (is_radar_admin()) with check (is_radar_admin());
create policy service_role_all_radar_items on public.radar_items as permissive for all to service_role using (true) with check (true);
create policy radar_admin_all_radar_settings on public.radar_settings as permissive for all to authenticated using (is_radar_admin()) with check (is_radar_admin());
create policy service_role_all_radar_settings on public.radar_settings as permissive for all to service_role using (true) with check (true);

-- Function execute grants (production state):
--   is_radar_admin():                    anon=yes authenticated=yes
--   radar_bulk_update_jev(jsonb):         anon=yes authenticated=yes
--   radar_bulk_update_translations(jsonb):anon=no  authenticated=yes
--   radar_get_unevaluated_top(...):       anon=no  authenticated=yes
--   radar_query_items(...):               anon=yes authenticated=yes
--   radar_upsert_items(jsonb):            anon=no  authenticated=yes

-- ---------------------------------------------------------------------------
-- Functions (verbatim from pg_get_functiondef)
-- ---------------------------------------------------------------------------

CREATE OR REPLACE FUNCTION public.is_radar_admin()
 RETURNS boolean
 LANGUAGE sql
 STABLE
 SET search_path TO 'public'
AS $function$
    SELECT COALESCE((((select auth.jwt()) -> 'app_metadata' ->> 'radar_admin')::boolean), false);
$function$
;

CREATE OR REPLACE FUNCTION public.radar_bulk_update_jev(p_evals jsonb)
 RETURNS integer
 LANGUAGE plpgsql
 SET search_path TO 'public'
AS $function$
DECLARE
    v_updated integer := 0;
BEGIN
    IF p_evals IS NULL OR jsonb_typeof(p_evals) <> 'array' OR jsonb_array_length(p_evals) = 0 THEN
        RETURN 0;
    END IF;

    WITH incoming AS (
        SELECT
            COALESCE(elem->>'id', '') AS id,
            COALESCE(NULLIF(elem->>'category', ''), 'WILD_PROJECT') AS jev_category,
            COALESCE(NULLIF(elem->>'playability', ''), 'DEMO_PAPER') AS jev_playability,
            round(COALESCE((elem->>'score')::numeric, 0.0), 1)::double precision AS jev_score,
            round(COALESCE((elem->>'hype_prob')::numeric, 0.0), 1)::double precision AS jev_hype_prob
        FROM jsonb_array_elements(p_evals) AS elem
        WHERE COALESCE(elem->>'id', '') <> ''
    )
    UPDATE public.radar_items t
    SET jev_category = i.jev_category,
        jev_playability = i.jev_playability,
        jev_score = i.jev_score,
        jev_hype_prob = i.jev_hype_prob,
        jev_evaluated = 1
    FROM incoming i
    WHERE t.id = i.id;

    GET DIAGNOSTICS v_updated = ROW_COUNT;
    RETURN v_updated;
END;
$function$
;

CREATE OR REPLACE FUNCTION public.radar_bulk_update_translations(p_translations jsonb)
 RETURNS integer
 LANGUAGE plpgsql
 SET search_path TO 'public'
AS $function$
DECLARE
    v_updated integer := 0;
BEGIN
    IF p_translations IS NULL OR jsonb_typeof(p_translations) <> 'array' OR jsonb_array_length(p_translations) = 0 THEN
        RETURN 0;
    END IF;

    WITH incoming AS (
        SELECT
            COALESCE(elem->>'id', '') AS id,
            COALESCE(elem->>'zh_title', '') AS zh_title,
            CASE
                WHEN jsonb_typeof(elem->'zh_highlights') = 'array' THEN elem->'zh_highlights'
                ELSE '[]'::jsonb
            END AS zh_highlights
        FROM jsonb_array_elements(p_translations) AS elem
        WHERE COALESCE(elem->>'id', '') <> ''
          AND COALESCE(elem->>'zh_title', '') <> ''
    )
    UPDATE public.radar_items t
    SET zh_title = i.zh_title,
        zh_highlights = i.zh_highlights,
        zh_translated = 1
    FROM incoming i
    WHERE t.id = i.id;

    GET DIAGNOSTICS v_updated = ROW_COUNT;
    RETURN v_updated;
END;
$function$
;

CREATE OR REPLACE FUNCTION public.radar_get_unevaluated_top(p_limit integer DEFAULT 28, p_sources text[] DEFAULT NULL::text[], p_priority_ids text[] DEFAULT NULL::text[])
 RETURNS SETOF radar_items
 LANGUAGE plpgsql
 STABLE
 SET search_path TO 'public'
AS $function$
DECLARE
    v_fresh_cutoff bigint := extract(epoch FROM now())::bigint - 86400;
    v_expanded text[] := ARRAY[]::text[];
    v_s text;
    v_safe_limit integer := GREATEST(1, LEAST(100, COALESCE(p_limit, 28)));
BEGIN
    IF p_sources IS NOT NULL THEN
        FOREACH v_s IN ARRAY p_sources LOOP
            IF v_s = 'x' THEN
                v_expanded := v_expanded || ARRAY['x_home', 'x_search'];
            ELSIF v_s IS NOT NULL AND btrim(v_s) <> '' THEN
                v_expanded := array_append(v_expanded, btrim(v_s));
            END IF;
        END LOOP;
    END IF;

    RETURN QUERY
    SELECT (q.rec).*
    FROM (
        SELECT r AS rec,
               CASE
                   WHEN cardinality(v_expanded) > 0 THEN
                       (CASE WHEN r.source = ANY(v_expanded) THEN 0 ELSE 1 END)
                   ELSE 0
               END AS src_tier,
               CASE
                   WHEN p_priority_ids IS NOT NULL AND cardinality(p_priority_ids) > 0 THEN
                       (CASE
                           WHEN r.id = ANY(p_priority_ids) THEN 0
                           WHEN r.discovered_at >= v_fresh_cutoff THEN 1
                           ELSE 2
                       END)
                   ELSE
                       (CASE WHEN r.discovered_at >= v_fresh_cutoff THEN 0 ELSE 1 END)
               END AS prio_tier,
               ((row_number() OVER (
                   PARTITION BY r.source_badge
                   ORDER BY r.signal_score DESC, r.created_at_ts DESC
               ) - 1) / 5) AS ch_wave,
               r.signal_score AS sig,
               r.created_at_ts AS cts
        FROM public.radar_items r
        WHERE r.jev_evaluated = 0
    ) q
    ORDER BY q.src_tier ASC, q.prio_tier ASC, q.ch_wave ASC, q.sig DESC, q.cts DESC
    LIMIT v_safe_limit;
END;
$function$
;

CREATE OR REPLACE FUNCTION public.radar_query_items(p_source text DEFAULT 'all'::text, p_category text DEFAULT 'all'::text, p_playability text DEFAULT 'all'::text, p_has_video boolean DEFAULT false, p_starred_only boolean DEFAULT false, p_include_noise boolean DEFAULT false, p_q text DEFAULT ''::text, p_sort text DEFAULT 'combo'::text, p_hours integer DEFAULT 0, p_page integer DEFAULT 1, p_page_size integer DEFAULT 10)
 RETURNS jsonb
 LANGUAGE plpgsql
 STABLE
 SET search_path TO 'public'
AS $function$
DECLARE
    v_cutoff bigint := CASE
        WHEN COALESCE(p_hours, 0) > 0 THEN extract(epoch FROM now())::bigint - (p_hours::bigint * 3600)
        ELSE 0
    END;
    v_sources text[] := ARRAY[]::text[];
    v_tok text;
    v_q_clean text := btrim(COALESCE(p_q, ''));
    v_q_esc text := '';
    v_total integer := 0;
    v_page_size integer := GREATEST(1, LEAST(100, COALESCE(p_page_size, 10)));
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
BEGIN
    IF COALESCE(p_source, 'all') <> 'all' AND btrim(p_source) <> '' THEN
        FOREACH v_tok IN ARRAY string_to_array(p_source, ',') LOOP
            v_tok := btrim(v_tok);
            IF v_tok = 'x' THEN
                v_sources := v_sources || ARRAY['x_home', 'x_search'];
            ELSIF v_tok <> '' THEN
                v_sources := array_append(v_sources, v_tok);
            END IF;
        END LOOP;
    END IF;

    IF v_q_clean <> '' THEN
        v_q_esc := '%' || replace(replace(replace(v_q_clean, '\', '\\'), '%', '\%'), '_', '\_') || '%';
    END IF;

    SELECT COUNT(*)::integer
    INTO v_total
    FROM public.radar_items r
    WHERE (p_include_noise OR p_starred_only OR (r.jev_category <> 'NOISE' AND (r.jev_evaluated = 0 OR r.jev_hype_prob < 75.0)))
      AND (v_cutoff = 0 OR p_starred_only OR r.created_at_ts >= v_cutoff)
      AND (cardinality(v_sources) = 0 OR r.source = ANY(v_sources))
      AND (COALESCE(p_category, 'all') = 'all' OR r.jev_category = p_category)
      AND (COALESCE(p_playability, 'all') = 'all' OR r.jev_playability = p_playability)
      AND (NOT COALESCE(p_has_video, false) OR r.video_url <> '')
      AND (NOT COALESCE(p_starred_only, false) OR r.starred = 1)
      AND (
          v_q_esc = ''
          OR r.zh_title ILIKE v_q_esc ESCAPE '\'
          OR r.raw_title ILIKE v_q_esc ESCAPE '\'
          OR r.raw_text ILIKE v_q_esc ESCAPE '\'
          OR (r.zh_highlights::text) ILIKE v_q_esc ESCAPE '\'
          OR r.author_handle ILIKE v_q_esc ESCAPE '\'
      );

    v_total_pages := GREATEST(1, (v_total + v_page_size - 1) / v_page_size);
    v_page := LEAST(GREATEST(1, COALESCE(p_page, 1)), v_total_pages);
    v_offset := (v_page - 1) * v_page_size;

    SELECT COALESCE(jsonb_agg(to_jsonb(sub)), '[]'::jsonb)
    INTO v_items
    FROM (
        SELECT r.*
        FROM public.radar_items r
        WHERE (p_include_noise OR p_starred_only OR (r.jev_category <> 'NOISE' AND (r.jev_evaluated = 0 OR r.jev_hype_prob < 75.0)))
          AND (v_cutoff = 0 OR p_starred_only OR r.created_at_ts >= v_cutoff)
          AND (cardinality(v_sources) = 0 OR r.source = ANY(v_sources))
          AND (COALESCE(p_category, 'all') = 'all' OR r.jev_category = p_category)
          AND (COALESCE(p_playability, 'all') = 'all' OR r.jev_playability = p_playability)
          AND (NOT COALESCE(p_has_video, false) OR r.video_url <> '')
          AND (NOT COALESCE(p_starred_only, false) OR r.starred = 1)
          AND (
              v_q_esc = ''
              OR r.zh_title ILIKE v_q_esc ESCAPE '\'
              OR r.raw_title ILIKE v_q_esc ESCAPE '\'
              OR r.raw_text ILIKE v_q_esc ESCAPE '\'
              OR (r.zh_highlights::text) ILIKE v_q_esc ESCAPE '\'
              OR r.author_handle ILIKE v_q_esc ESCAPE '\'
          )
        ORDER BY
            CASE WHEN p_sort = 'latest' THEN r.created_at_ts END DESC NULLS LAST,
            CASE WHEN p_sort = 'latest' THEN r.jev_score END DESC NULLS LAST,

            CASE WHEN p_sort = 'views' THEN COALESCE((r.metrics->>'views')::bigint, 0) END DESC NULLS LAST,
            CASE WHEN p_sort = 'views' THEN r.signal_score END DESC NULLS LAST,
            CASE WHEN p_sort = 'views' THEN r.jev_score END DESC NULLS LAST,

            CASE WHEN p_sort = 'bookmarks' THEN r.signal_score END DESC NULLS LAST,
            CASE WHEN p_sort = 'bookmarks' THEN r.jev_score END DESC NULLS LAST,

            CASE WHEN p_sort = 'score' THEN r.jev_evaluated END DESC NULLS LAST,
            CASE WHEN p_sort = 'score' THEN r.jev_score END DESC NULLS LAST,
            CASE WHEN p_sort = 'score' THEN r.signal_score END DESC NULLS LAST,
            CASE WHEN p_sort = 'score' THEN r.created_at_ts END DESC NULLS LAST,

            CASE WHEN p_sort NOT IN ('latest', 'views', 'bookmarks', 'score') THEN r.jev_evaluated END DESC NULLS LAST,
            CASE WHEN p_sort NOT IN ('latest', 'views', 'bookmarks', 'score') THEN (
                CASE WHEN r.jev_evaluated = 1 THEN (
                    r.jev_score * 0.55 + r.signal_score * 0.45
                    + (CASE WHEN r.jev_playability = 'READY_NOW' THEN 6.0 WHEN r.jev_playability = 'WAITLIST_HYPE' THEN -10.0 ELSE 0.0 END)
                    - GREATEST(0.0, (r.jev_hype_prob - 45.0) * 0.35)
                ) ELSE r.signal_score * 0.80 END
            ) END DESC NULLS LAST,
            CASE WHEN p_sort NOT IN ('latest', 'views', 'bookmarks', 'score') THEN r.created_at_ts END DESC NULLS LAST,
            r.id DESC
        LIMIT v_page_size OFFSET v_offset
    ) sub;

    SELECT
        COALESCE(SUM(CASE WHEN source IN ('x_home', 'x_search') THEN 1 ELSE 0 END), 0)::integer,
        COALESCE(SUM(CASE WHEN source = 'huggingface' THEN 1 ELSE 0 END), 0)::integer,
        COALESCE(SUM(CASE WHEN source = 'github' THEN 1 ELSE 0 END), 0)::integer,
        COALESCE(SUM(CASE WHEN source = 'reddit' THEN 1 ELSE 0 END), 0)::integer,
        COALESCE(SUM(CASE WHEN source = 'hackernews' THEN 1 ELSE 0 END), 0)::integer
    INTO v_cnt_x, v_cnt_hf, v_cnt_gh, v_cnt_rd, v_cnt_hn
    FROM public.radar_items
    WHERE jev_category <> 'NOISE'
      AND (jev_evaluated = 0 OR jev_hype_prob < 75.0)
      AND (v_cutoff = 0 OR created_at_ts >= v_cutoff);

    SELECT COUNT(*)::integer INTO v_cnt_star FROM public.radar_items WHERE starred = 1;

    RETURN jsonb_build_object(
        'items', v_items,
        'total', v_total,
        'page', v_page,
        'page_size', v_page_size,
        'total_pages', v_total_pages,
        'source_counts', jsonb_build_object(
            'x', v_cnt_x,
            'huggingface', v_cnt_hf,
            'github', v_cnt_gh,
            'reddit', v_cnt_rd,
            'hackernews', v_cnt_hn,
            'starred', v_cnt_star
        )
    );
END;
$function$
;

CREATE OR REPLACE FUNCTION public.radar_upsert_items(p_items jsonb)
 RETURNS jsonb
 LANGUAGE plpgsql
 SET search_path TO 'public'
AS $function$
DECLARE
    v_now bigint := extract(epoch FROM now())::bigint;
    v_inserted integer := 0;
    v_new_ids text[] := ARRAY[]::text[];
    v_it jsonb;
    v_id text;
    v_ckey text;
    v_badge text;
    v_existing public.radar_items%ROWTYPE;
    v_merged_sources jsonb;
    v_links jsonb;
    v_lk jsonb;
    v_metrics jsonb;
    v_mk text;
    v_mv jsonb;
    v_new_sig double precision;
BEGIN
    IF p_items IS NULL OR jsonb_typeof(p_items) <> 'array' THEN
        RETURN jsonb_build_object('inserted', 0, 'new_ids', '[]'::jsonb);
    END IF;

    FOR v_it IN SELECT value FROM jsonb_array_elements(p_items) LOOP
        v_id := COALESCE(v_it->>'id', '');
        IF v_id = '' THEN
            CONTINUE;
        END IF;
        v_ckey := COALESCE(NULLIF(v_it->>'canonical_key', ''), v_id);
        v_badge := COALESCE(NULLIF(v_it->>'source_badge', ''), COALESCE(v_it->>'source', 'unknown'));

        SELECT * INTO v_existing
        FROM public.radar_items
        WHERE id = v_id OR canonical_key = v_ckey
        LIMIT 1;

        IF FOUND THEN
            SELECT COALESCE(jsonb_agg(DISTINCT elem), '[]'::jsonb)
            INTO v_merged_sources
            FROM (
                SELECT jsonb_array_elements_text(COALESCE(v_existing.sources_merged, '[]'::jsonb)) AS elem
                UNION
                SELECT v_existing.source_badge
                UNION
                SELECT v_badge
            ) s
            WHERE elem IS NOT NULL AND elem <> '';

            v_links := COALESCE(v_existing.project_links, '[]'::jsonb);
            IF jsonb_typeof(v_it->'project_links') = 'array' THEN
                FOR v_lk IN SELECT value FROM jsonb_array_elements(v_it->'project_links') LOOP
                    IF COALESCE(v_lk->>'url', '') <> '' AND NOT EXISTS (
                        SELECT 1 FROM jsonb_array_elements(v_links) e WHERE e->>'url' = v_lk->>'url'
                    ) THEN
                        v_links := v_links || jsonb_build_array(v_lk);
                    END IF;
                END LOOP;
            END IF;

            v_new_sig := GREATEST(
                COALESCE(v_existing.signal_score, 0.0),
                COALESCE((v_it->>'signal_score')::double precision, 0.0)
            );
            IF jsonb_array_length(v_merged_sources) > 1 THEN
                v_new_sig := LEAST(100.0, v_new_sig + 8.0);
            END IF;

            v_metrics := COALESCE(v_existing.metrics, '{}'::jsonb);
            IF jsonb_typeof(v_it->'metrics') = 'object' THEN
                FOR v_mk, v_mv IN SELECT key, value FROM jsonb_each(v_it->'metrics') LOOP
                    IF jsonb_typeof(v_mv) = 'number' AND jsonb_typeof(v_metrics->v_mk) = 'number' THEN
                        IF (v_mv::text)::double precision > (v_metrics->>v_mk)::double precision THEN
                            v_metrics := jsonb_set(v_metrics, ARRAY[v_mk], v_mv, true);
                        END IF;
                    ELSIF v_mv IS NOT NULL AND v_mv <> 'null'::jsonb AND v_mv <> '""'::jsonb AND NOT (v_metrics ? v_mk) THEN
                        v_metrics := jsonb_set(v_metrics, ARRAY[v_mk], v_mv, true);
                    END IF;
                END LOOP;
            END IF;

            UPDATE public.radar_items
            SET sources_merged = v_merged_sources,
                project_links = v_links,
                video_url = COALESCE(NULLIF(v_existing.video_url, ''), COALESCE(v_it->>'video_url', '')),
                image_url = COALESCE(NULLIF(v_existing.image_url, ''), COALESCE(v_it->>'image_url', '')),
                metrics = v_metrics,
                signal_score = round(v_new_sig::numeric, 2)::double precision
            WHERE id = v_existing.id;
        ELSE
            INSERT INTO public.radar_items (
                id, canonical_key, source, source_badge, sources_merged,
                author, author_handle, author_followers,
                raw_title, raw_text, zh_title, zh_highlights,
                original_url, project_links, video_url, image_url,
                metrics, signal_score, jev_category, jev_playability,
                jev_score, jev_hype_prob, jev_evaluated, zh_translated,
                starred, created_at_ts, discovered_at
            ) VALUES (
                v_id,
                v_ckey,
                COALESCE(v_it->>'source', 'unknown'),
                v_badge,
                jsonb_build_array(v_badge),
                COALESCE(v_it->>'author', ''),
                COALESCE(v_it->>'author_handle', ''),
                COALESCE((v_it->>'author_followers')::bigint, 0),
                COALESCE(v_it->>'raw_title', ''),
                COALESCE(v_it->>'raw_text', ''),
                COALESCE(v_it->>'zh_title', ''),
                CASE WHEN jsonb_typeof(v_it->'zh_highlights') = 'array' THEN v_it->'zh_highlights' ELSE '[]'::jsonb END,
                COALESCE(v_it->>'original_url', ''),
                CASE WHEN jsonb_typeof(v_it->'project_links') = 'array' THEN v_it->'project_links' ELSE '[]'::jsonb END,
                COALESCE(v_it->>'video_url', ''),
                COALESCE(v_it->>'image_url', ''),
                CASE WHEN jsonb_typeof(v_it->'metrics') = 'object' THEN v_it->'metrics' ELSE '{}'::jsonb END,
                round(COALESCE((v_it->>'signal_score')::numeric, 0.0), 2)::double precision,
                COALESCE(NULLIF(v_it->>'jev_category', ''), 'PENDING'),
                COALESCE(NULLIF(v_it->>'jev_playability', ''), 'PENDING'),
                COALESCE((v_it->>'jev_score')::double precision, 0.0),
                COALESCE((v_it->>'jev_hype_prob')::double precision, 0.0),
                COALESCE((v_it->>'jev_evaluated')::integer, 0),
                COALESCE((v_it->>'zh_translated')::integer, 0),
                0,
                COALESCE(NULLIF((v_it->>'created_at_ts')::bigint, 0), v_now),
                v_now
            );
            v_inserted := v_inserted + 1;
            v_new_ids := array_append(v_new_ids, v_id);
        END IF;
    END LOOP;

    RETURN jsonb_build_object(
        'inserted', v_inserted,
        'new_ids', to_jsonb(v_new_ids)
    );
END;
$function$
;
