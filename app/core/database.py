"""
Storage entry point. The radar stores everything in Supabase (`public.radar_items`,
`public.radar_settings`, `public.radar_metric_snapshots`); see supabase/migrations/.

`radar_db` is kept as the single import used by the API layer so callers stay unchanged.
"""

from app.core.supabase_store import SupabaseRadarStore, supabase_store

RadarDatabase = SupabaseRadarStore
radar_db: SupabaseRadarStore = supabase_store
