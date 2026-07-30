namespace RankFlow.Ingestion.Api.Configuration;

public static class HealthEndpoints
{
    public static void MapHealthEndpoints(this WebApplication app)
    {
        app.MapGet("/health", () => Results.Ok(new
        {
            status = "healthy",
            service = "ingestion-api",
            timestamp = DateTimeOffset.UtcNow
        }));

        app.MapGet("/ready", () =>
        {
            var publisher = app.Services.GetRequiredService<Services.EventPublisher>();
            var ready = publisher.IsConnected();

            return ready
                ? Results.Ok(new { status = "ready", service = "ingestion-api", kafka = "connected" })
                : Results.StatusCode(503);
        });
    }
}
