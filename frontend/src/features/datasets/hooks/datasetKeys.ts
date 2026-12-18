export const datasetKeys = {
  all: ['datasets'] as const,
  lists: () => [...datasetKeys.all, 'list'] as const,
  list: (page: number) => [...datasetKeys.lists(), { page }] as const,
  details: () => [...datasetKeys.all, 'detail'] as const,
  detail: (datasetId: string) =>
    [...datasetKeys.details(), datasetId] as const,
}
