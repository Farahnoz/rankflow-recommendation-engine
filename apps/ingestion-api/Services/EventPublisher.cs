using System.Diagnostics;
using System.Text.Json;
using Confluent.Kafka;
using Microsoft.Extensions.Options;
using RankFlow.Ingestion.Api.Configuration;
using RankFlow.Ingestion.Api.Models;

namespace RankFlow.Ingestion.Api.Services;

public class EventPublisher : IDisposable
{
    private readonly IProducer<string, string> _producer;
    private readonly string _topic;
    private readonly ILogger<EventPublisher> _logger;
    private readonly MetricsService _metrics;

    public EventPublisher(
        IOptions<KafkaSettings> settings,
        ILogger<EventPublisher> logger,
        MetricsService metrics)
    {
        _topic = settings.Value.Topic;
        _logger = logger;
        _metrics = metrics;

        var config = new ProducerConfig
        {
            BootstrapServers = settings.Value.BootstrapServers,
            EnableIdempotence = true,
            Acks = Acks.All,
            MessageTimeoutMs = 5000,
            RetryBackoffMs = settings.Value.RetryBackoffMs,
        };

        _producer = new ProducerBuilder<string, string>(config).Build();
    }

    public bool IsConnected()
    {
        try
        {
            var _ = _producer.Name;
            return true;
        }
        catch
        {
            return false;
        }
    }

    public async Task<DeliveryResult<string, string>> PublishAsync(
        EventRequest eventRequest,
        CancellationToken cancellationToken)
    {
        var sw = Stopwatch.StartNew();
        var message = JsonSerializer.Serialize(eventRequest);
        var headers = new Headers
        {
            new Header("event_type", System.Text.Encoding.UTF8.GetBytes(eventRequest.EventType)),
            new Header("schema_version", System.Text.Encoding.UTF8.GetBytes(eventRequest.SchemaVersion)),
            new Header("correlation_id", System.Text.Encoding.UTF8.GetBytes(eventRequest.CorrelationId ?? "")),
        };

        try
        {
            var result = await _producer.ProduceAsync(
                _topic,
                new Message<string, string>
                {
                    Key = eventRequest.EventId,
                    Value = message,
                    Headers = headers,
                    Timestamp = new Timestamp(DateTimeOffset.UtcNow),
                },
                cancellationToken);

            sw.Stop();

            _metrics.RecordPublishDuration(sw.ElapsedMilliseconds);
            _metrics.IncrementPublished();

            _logger.LogInformation(
                "Event {EventId} published to topic {Topic} partition {Partition} offset {Offset} in {Duration}ms",
                eventRequest.EventId, _topic, result.Partition, result.Offset, sw.ElapsedMilliseconds);

            return result;
        }
        catch (ProduceException<string, string> ex)
        {
            sw.Stop();
            _metrics.IncrementPublishErrors();

            _logger.LogError(ex,
                "Failed to publish event {EventId} to topic {Topic}: {Error}",
                eventRequest.EventId, _topic, ex.Error.Reason);

            throw;
        }
    }

    public void Dispose()
    {
        _producer?.Dispose();
    }
}
