export async function register() {
  if (process.env.NEXT_RUNTIME !== "nodejs") return;
  const { ensureReady } = await import("./app/api/_lib/db");
  await ensureReady();
  const { startDispatcher } = await import("./lib/dispatcher");
  startDispatcher();
}
