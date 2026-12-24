const midnight = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();

/** When something was, as short as possible: "heute 14:05", "gestern 09:30", "03.12.2026". */
export function when(seconds: number, now = new Date()): string {
  const date = new Date(seconds * 1000);
  const days = Math.round((midnight(now) - midnight(date)) / 86_400_000); // a day may have 23 or 25 hours
  if (days !== 0 && days !== 1) {
    return date.toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit", year: "numeric" });
  }
  const time = date.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });
  return `${days ? "gestern" : "heute"} ${time}`;
}
