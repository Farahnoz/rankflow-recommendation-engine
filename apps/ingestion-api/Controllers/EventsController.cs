using System.Diagnostics;
using Microsoft.AspNetCore.Mvc;
using RankFlow.Ingestion.Api.Models;
using RankFlow.Ingestion.Api.Services;

namespace RankFlow.Ingestion.Api.Controllers;

[ApiController]
[Route("api/v1/events")]
public class EventsController : ControllerBase
{
    private readonly IdempotencyService _idempotency;
    private readonly EventPublisher _publisher;
    private readonly MetricsService _metrics;
    private readonly ILogger<EventsController> _logger;

    public EventsController(
        IdempotencyService idempotency,
        EventPublisher publisher,
        MetricsService metrics,
        ILogger<EventsController> logger)
    {
        _idempotency = idempotency;
        _publisher = publisher;
        _metrics = metrics;
        _logger = logger;
    }

    [HttpPost]
    public async Task<IActionResult> SubmitEvent(
        [FromBody] EventRequest request,
        CancellationToken cancellationToken)
    {
        var sw = Stopwatch.StartNew();
        _metrics.IncrementReceived();

        var correlationId = request.CorrelationId ?? Guid.NewGuid().ToString();
        using var _ = _logger.BeginScope(new Dictionary<string, object>
        {
            ["CorrelationId"] = correlationId,
            ["EventId"] = request.EventId,
            ["EventType"] = request.EventType,
        });

        var isDuplicate = await _idempotency.IsDuplicateAsync(request.EventId);
        if (isDuplicate)
        {
            sw.Stop();
            _metrics.RecordRequestDuration(sw.ElapsedMilliseconds);

            _logger.LogInformation("Duplicate event rejected: {EventId}", request.EventId);

            return Conflict(new EventResponse
            {
                EventId = request.EventId,
                Accepted = false,
                Duplicate = true,
                Message = "Duplicate event. This event ID has already been processed.",
            });
        }

        if (!ModelState.IsValid)
        {
            sw.Stop();
            _metrics.IncrementRejected();
            _metrics.RecordRequestDuration(sw.ElapsedMilliseconds);

            var errors = ModelState
                .Where(e => e.Value?.Errors.Count > 0)
                .SelectMany(e => e.Value!.Errors.Select(err => new ValidationError
                {
                    Field = e.Key,
                    Message = err.ErrorMessage,
                }))
                .ToList();

            _logger.LogWarning("Event {EventId} rejected due to validation errors", request.EventId);

            return BadRequest(new ErrorResponse
            {
                Code = "VALIDATION_ERROR",
                Message = "One or more validation errors occurred.",
                Errors = errors,
            });
        }

        try
        {
            await _publisher.PublishAsync(request, cancellationToken);
        }
        catch (Exception ex)
        {
            sw.Stop();
            _metrics.RecordRequestDuration(sw.ElapsedMilliseconds);

            _logger.LogError(ex, "Failed to publish event {EventId}", request.EventId);

            return StatusCode(503, new ErrorResponse
            {
                Code = "PUBLISH_ERROR",
                Message = "Failed to publish event. Please retry.",
            });
        }

        await _idempotency.MarkProcessedAsync(request.EventId);

        _metrics.IncrementAccepted();
        sw.Stop();
        _metrics.RecordRequestDuration(sw.ElapsedMilliseconds);

        _logger.LogInformation(
            "Event {EventId} accepted and published in {Duration}ms",
            request.EventId, sw.ElapsedMilliseconds);

        return Accepted(new EventResponse
        {
            EventId = request.EventId,
            Accepted = true,
            Duplicate = false,
            Message = "Event accepted for processing.",
        });
    }
}
