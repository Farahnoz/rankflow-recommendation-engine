using FluentValidation.TestHelper;
using RankFlow.Ingestion.Api.Models;
using RankFlow.Ingestion.Api.Validation;

namespace RankFlow.Ingestion.Api.Tests.Validation;

public class EventRequestValidatorTests
{
    private readonly EventRequestValidator _validator = new();

    private static EventRequest CreateValidRequest() => new()
    {
        EventId = Guid.NewGuid().ToString(),
        SchemaVersion = "1.0",
        EventType = "item_view",
        OccurredAt = DateTime.UtcNow.AddSeconds(-10),
        ReceivedAt = DateTime.UtcNow,
        UserId = "usr_2a3b4c5d",
        SessionId = "sess_b4a3c2d1",
        ItemId = "veh_9f8e7d6c",
        Source = "mobile-app",
        CorrelationId = Guid.NewGuid().ToString(),
    };

    [Fact]
    public void Valid_request_passes_all_validations()
    {
        var request = CreateValidRequest();
        var result = _validator.TestValidate(request);
        result.ShouldNotHaveAnyValidationErrors();
    }

    [Fact]
    public void Missing_event_id_fails()
    {
        var request = CreateValidRequest();
        request.EventId = string.Empty;
        var result = _validator.TestValidate(request);
        result.ShouldHaveValidationErrorFor(r => r.EventId);
    }

    [Fact]
    public void Invalid_event_id_format_fails()
    {
        var request = CreateValidRequest();
        request.EventId = "not-a-uuid";
        var result = _validator.TestValidate(request);
        result.ShouldHaveValidationErrorFor(r => r.EventId);
    }

    [Theory]
    [InlineData("")]
    [InlineData("invalid")]
    [InlineData("v1.0")]
    public void Invalid_schema_version_fails(string version)
    {
        var request = CreateValidRequest();
        request.SchemaVersion = version;
        var result = _validator.TestValidate(request);
        result.ShouldHaveValidationErrorFor(r => r.SchemaVersion);
    }

    [Fact]
    public void Unknown_event_type_fails()
    {
        var request = CreateValidRequest();
        request.EventType = "unknown_type";
        var result = _validator.TestValidate(request);
        result.ShouldHaveValidationErrorFor(r => r.EventType);
    }

    [Fact]
    public void Missing_both_user_id_and_anonymous_id_fails()
    {
        var request = CreateValidRequest();
        request.UserId = null;
        request.AnonymousId = null;
        var result = _validator.TestValidate(request);
        result.ShouldHaveAnyValidationError();
    }

    [Fact]
    public void Anonymous_id_without_user_id_passes()
    {
        var request = CreateValidRequest();
        request.UserId = null;
        request.AnonymousId = "anon_f8e7d6c5";
        var result = _validator.TestValidate(request);
        result.ShouldNotHaveAnyValidationErrors();
    }

    [Fact]
    public void Future_timestamp_fails()
    {
        var request = CreateValidRequest();
        request.OccurredAt = DateTime.UtcNow.AddHours(1);
        var result = _validator.TestValidate(request);
        result.ShouldHaveValidationErrorFor(r => r.OccurredAt);
    }

    [Fact]
    public void Empty_source_fails()
    {
        var request = CreateValidRequest();
        request.Source = string.Empty;
        var result = _validator.TestValidate(request);
        result.ShouldHaveValidationErrorFor(r => r.Source);
    }

    [Fact]
    public void Metadata_too_large_fails()
    {
        var request = CreateValidRequest();
        request.Metadata = new Dictionary<string, string>
        {
            { "data", new string('x', 5000) }
        };
        var result = _validator.TestValidate(request);
        result.ShouldHaveAnyValidationError();
    }

    [Fact]
    public void Invalid_correlation_id_fails()
    {
        var request = CreateValidRequest();
        request.CorrelationId = "not-a-uuid";
        var result = _validator.TestValidate(request);
        result.ShouldHaveValidationErrorFor(r => r.CorrelationId);
    }

    [Theory]
    [InlineData("item_view")]
    [InlineData("search")]
    [InlineData("favorite")]
    [InlineData("unfavorite")]
    [InlineData("seller_contact")]
    [InlineData("purchase")]
    [InlineData("session_start")]
    [InlineData("session_end")]
    public void Valid_event_types_pass(string eventType)
    {
        var request = CreateValidRequest();
        request.EventType = eventType;
        var result = _validator.TestValidate(request);
        result.ShouldNotHaveAnyValidationErrors();
    }

    [Fact]
    public void Source_exceeds_max_length_fails()
    {
        var request = CreateValidRequest();
        request.Source = new string('a', 65);
        var result = _validator.TestValidate(request);
        result.ShouldHaveValidationErrorFor(r => r.Source);
    }
}
