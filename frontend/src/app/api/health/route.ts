// Dashboard liveness route (container healthcheck). Independent of the backend.
export async function GET() {
  return Response.json({ status: "ok", service: "stark-dashboard" });
}
