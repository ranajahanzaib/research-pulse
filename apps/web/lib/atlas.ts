import { z } from "zod";

export const topicSchema = z.object({
  id: z.string(),
  name: z.string(),
  field: z.string(),
  color: z.string(),
  papers: z.number(),
  share: z.number().nullable(),
  growth: z.number().nullable(),
  x: z.number(),
  y: z.number(),
  size: z.number(),
  history: z.array(
    z.object({
      year: z.number(),
      papers: z.number(),
      release_share: z.number(),
    }),
  ),
  cohort_year_range: z.tuple([z.number(), z.number()]).nullable().optional(),
  field_normalized_share: z.number().nullable().optional(),
  age_matched_share: z.number().nullable().optional(),
  field_history: z.array(z.object({ year: z.number(), field: z.string(), field_share: z.number().nullable() })).optional(),
});
export const atlasSchema = z.object({
  schema_version: z.string(),
  release_id: z.string(),
  corpus: z.string(),
  synthetic: z.boolean(),
  source: z.string(),
  position_method: z.string(),
  year_range: z.tuple([z.number(), z.number()]).nullable(),
  coverage: z.object({ topics_total: z.number(), topics_in_atlas: z.number() }).passthrough(),
  quality: z.record(z.string(), z.unknown()),
  topics: z.array(topicSchema),
  works: z.array(z.record(z.string(), z.unknown())).default([]),
  metric_method: z.record(z.string(), z.unknown()).optional(),
  notice: z.string().optional(),
});
export type Atlas = z.infer<typeof atlasSchema>;
export type AtlasTopic = z.infer<typeof topicSchema>;
