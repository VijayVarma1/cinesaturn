/** One-shot project selection for a studio opened from global search or a notification.
 *  App calls requestProject(page, id) before switching page; the studio reads it once as its initial selection.
 *  Nothing is stored beyond that hand-over, so normal navigation keeps each studio's usual default. */
const pending = new Map<string, number>();

export function requestProject(page: string, projectId: number | null): void {
  pending.clear();
  if (projectId !== null) pending.set(page, projectId);
}

export function takeRequestedProject(page: string): number | null {
  const id = pending.get(page);
  pending.delete(page);
  return id ?? null;
}
