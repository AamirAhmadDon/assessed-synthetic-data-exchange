export function parsePageParam(value: string | null): number {
  if (!value) return 1
  const parsed = Number(value)
  if (!Number.isInteger(parsed) || parsed < 1) return 1
  return parsed
}
