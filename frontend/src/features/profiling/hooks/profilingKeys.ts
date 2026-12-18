export const profilingKeys = {
  all: ['profiling'] as const,
  details: () => [...profilingKeys.all, 'detail'] as const,
  detail: (datasetId: string) =>
    [...profilingKeys.details(), datasetId] as const,
}
