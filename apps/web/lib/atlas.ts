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
export const conceptSchema = z.object({
  id: z.string(),
  label: z.string(),
  documents: z.number(),
  fields: z.array(z.string()),
  year_range: z.tuple([z.number(), z.number()]),
  adoption: z.array(z.object({
    field: z.string(), year: z.number(), works: z.number(), cohort_works: z.number(), share: z.number(),
  })),
  citation_flows: z.array(z.object({
    source_field: z.string(), target_field: z.string(), observed_reference_edges: z.number(),
    source_works: z.number(), target_works: z.number(),
  })),
  related_concepts: z.array(z.object({
    concept: z.string(), shared_abstracts: z.number(), relationship_type: z.string(),
  })),
  representative_works: z.array(z.object({
    id: z.string(), title: z.string().nullable(), year: z.number().nullable(),
    field: z.string(), doi: z.string().nullable(), cited_by_count: z.number().nullable(),
  })),
});
const conceptCoverageSchema = z.object({
  release_works: z.number(), abstracts_available: z.number(), eligible_abstracts: z.number(),
  publication_year_known: z.number(), field_known: z.number(), concepts_retained: z.number(),
  observed_within_release_reference_edges: z.number(),
  thresholds: z.object({ minimum_documents: z.number(), minimum_fields: z.number(),
    minimum_complete_years: z.number(), maximum_concepts: z.number() }),
  method: z.string(),
}).passthrough();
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
  concepts: z.array(conceptSchema).default([]),
  concept_coverage: conceptCoverageSchema.optional(),
  works: z.array(z.record(z.string(), z.unknown())).default([]),
  metric_method: z.record(z.string(), z.unknown()).optional(),
  notice: z.string().optional(),
});
export type Atlas = z.infer<typeof atlasSchema>;
export type AtlasTopic = z.infer<typeof topicSchema>;
export type AtlasConcept = z.infer<typeof conceptSchema>;
export type ConceptCoverage = z.infer<typeof conceptCoverageSchema>;
