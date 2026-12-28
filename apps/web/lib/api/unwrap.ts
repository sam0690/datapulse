/* openapi-fetch does not throw on HTTP errors; use this where React Query should show the error state. */
export async function unwrap<T>(req: Promise<{ data?: T }>): Promise<T> {
  const { data } = await req;
  if (data === undefined) throw new Error("Request failed");
  return data;
}

/* The API's own words for a failed request (problem+json), or `fallback`. */
export const problemDetail = (error: unknown, fallback: string) => (error as { detail?: string } | undefined)?.detail ?? fallback;

/* Header for optimistic locking: the save is refused if someone else changed the record. */
export const ifMatch = (version: number) => ({ "if-match": `"${version}"` });
