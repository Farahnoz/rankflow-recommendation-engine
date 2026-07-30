using FluentValidation;
using RankFlow.Ingestion.Api.Models;

namespace RankFlow.Ingestion.Api.Validation;

public class EventRequestValidator : AbstractValidator<EventRequest>
{
    private static readonly HashSet<string> ValidEventTypes = new(StringComparer.OrdinalIgnoreCase)
    {
        "item_view", "search", "favorite", "unfavorite",
        "seller_contact", "purchase", "session_start", "session_end"
    };

    public EventRequestValidator()
    {
        RuleFor(x => x.EventId)
            .NotEmpty().WithMessage("Event ID is required")
            .Must(id => Guid.TryParse(id, out _)).WithMessage("Event ID must be a valid UUID v4");

        RuleFor(x => x.SchemaVersion)
            .NotEmpty().WithMessage("Schema version is required")
            .Matches(@"^\d+\.\d+$").WithMessage("Schema version must be in format 'major.minor'");

        RuleFor(x => x.EventType)
            .NotEmpty().WithMessage("Event type is required")
            .MaximumLength(64)
            .Must(type => ValidEventTypes.Contains(type))
            .WithMessage($"Event type must be one of: {string.Join(", ", ValidEventTypes)}");

        RuleFor(x => x.OccurredAt)
            .NotEmpty().WithMessage("Occurred at timestamp is required")
            .LessThanOrEqualTo(DateTime.UtcNow.AddMinutes(5))
            .WithMessage("Occurred at cannot be in the future (more than 5 minutes)");

        RuleFor(x => x.ReceivedAt)
            .NotEmpty().WithMessage("Received at timestamp is required");

        RuleFor(x => x)
            .Must(x => !string.IsNullOrEmpty(x.UserId) || !string.IsNullOrEmpty(x.AnonymousId))
            .WithMessage("Either user_id or anonymous_id must be provided");

        RuleFor(x => x.Source)
            .NotEmpty().WithMessage("Source is required")
            .MaximumLength(64);

        RuleFor(x => x.Metadata)
            .Must(m => m == null || System.Text.Json.JsonSerializer.Serialize(m).Length <= 4096)
            .WithMessage("Metadata must not exceed 4096 bytes");

        RuleFor(x => x.CorrelationId)
            .Must(id => string.IsNullOrEmpty(id) || Guid.TryParse(id, out _))
            .WithMessage("Correlation ID must be a valid UUID v4 when provided");
    }
}
