using System.Text.Json;

namespace RankFlow.Ingestion.Api.Models;

public class EventRequest
{
    public string EventId { get; set; } = string.Empty;
    public string SchemaVersion { get; set; } = "1.0";
    public string EventType { get; set; } = string.Empty;
    public DateTime OccurredAt { get; set; }
    public DateTime ReceivedAt { get; set; }
    public string? UserId { get; set; }
    public string? AnonymousId { get; set; }
    public string? SessionId { get; set; }
    public string? ItemId { get; set; }
    public string Source { get; set; } = string.Empty;
    public Dictionary<string, string>? Metadata { get; set; }
    public string? CorrelationId { get; set; }
}

public class EventResponse
{
    public string EventId { get; set; } = string.Empty;
    public bool Accepted { get; set; }
    public bool Duplicate { get; set; }
    public string Message { get; set; } = string.Empty;
}

public class ErrorResponse
{
    public string Code { get; set; } = string.Empty;
    public string Message { get; set; } = string.Empty;
    public List<ValidationError>? Errors { get; set; }
}

public class ValidationError
{
    public string Field { get; set; } = string.Empty;
    public string Message { get; set; } = string.Empty;
}
