/** Marks the lesson running now, or else the next one, in school time. */
export function markCurrent<T extends { start: string; end: string }>(lessons: T[]) {
  const now = new Date().toLocaleTimeString('en-GB', { timeZone: 'Asia/Kolkata' });
  const ahead = lessons.findIndex((l) => l.end > now);
  return lessons.map((l, i) => ({
    ...l,
    mark: i === ahead ? (l.start <= now ? 'app.dash.period.now' : 'app.dash.period.next') : null,
  }));
}
