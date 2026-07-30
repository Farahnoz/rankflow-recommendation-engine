using System.Diagnostics.Metrics;

namespace RankFlow.Ingestion.Api.Services;

public class MetricsService
{
    private readonly Counter<long> _eventsReceived;
    private readonly Counter<long> _eventsAccepted;
    private readonly Counter<long> _eventsRejected;
    private readonly Counter<long> _eventsDuplicate;
    private readonly Counter<long> _eventsPublished;
    private readonly Counter<long> _publishErrors;
    private readonly Histogram<double> _publishDuration;
    private readonly Histogram<double> _requestDuration;

    public MetricsService(IMeterFactory meterFactory)
    {
        var meter = meterFactory.Create("RankFlow.Ingestion.Api");

        _eventsReceived = meter.CreateCounter<long>("events_received_total");
        _eventsAccepted = meter.CreateCounter<long>("events_accepted_total");
        _eventsRejected = meter.CreateCounter<long>("events_rejected_total");
        _eventsDuplicate = meter.CreateCounter<long>("events_duplicate_total");
        _eventsPublished = meter.CreateCounter<long>("events_published_total");
        _publishErrors = meter.CreateCounter<long>("events_publish_errors_total");
        _publishDuration = meter.CreateHistogram<double>("kafka_produce_duration_ms");
        _requestDuration = meter.CreateHistogram<double>("http_request_duration_ms");
    }

    public void IncrementReceived() => _eventsReceived.Add(1);
    public void IncrementAccepted() => _eventsAccepted.Add(1);
    public void IncrementRejected() => _eventsRejected.Add(1);
    public void IncrementDuplicateDetected() => _eventsDuplicate.Add(1);
    public void IncrementPublished() => _eventsPublished.Add(1);
    public void IncrementPublishErrors() => _publishErrors.Add(1);
    public void RecordPublishDuration(double ms) => _publishDuration.Record(ms);
    public void RecordRequestDuration(double ms) => _requestDuration.Record(ms);
}
