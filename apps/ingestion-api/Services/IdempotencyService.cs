using System.Diagnostics;
using StackExchange.Redis;

namespace RankFlow.Ingestion.Api.Services;

public class IdempotencyService
{
    private readonly IDatabase _redis;
    private readonly ILogger<IdempotencyService> _logger;
    private readonly MetricsService _metrics;
    private static readonly TimeSpan DedupTtl = TimeSpan.FromHours(24);

    public IdempotencyService(
        IConnectionMultiplexer redis,
        ILogger<IdempotencyService> logger,
        MetricsService metrics)
    {
        _redis = redis.GetDatabase();
        _logger = logger;
        _metrics = metrics;
    }

    public async Task<bool> IsDuplicateAsync(string eventId)
    {
        var sw = Stopwatch.StartNew();
        var key = $"dedup:{eventId}";

        try
        {
            var exists = await _redis.StringGetAsync(key).ConfigureAwait(false);
            sw.Stop();

            if (exists.HasValue)
            {
                _logger.LogWarning("Duplicate event detected: {EventId} (checked in {Duration}ms)", eventId, sw.ElapsedMilliseconds);
                _metrics.IncrementDuplicateDetected();
                return true;
            }

            return false;
        }
        catch (RedisConnectionException ex)
        {
            sw.Stop();
            _logger.LogWarning(ex, "Redis unavailable for idempotency check on {EventId}, allowing through", eventId);
            return false;
        }
    }

    public async Task MarkProcessedAsync(string eventId)
    {
        var key = $"dedup:{eventId}";

        try
        {
            await _redis.StringSetAsync(key, "1", DedupTtl).ConfigureAwait(false);
        }
        catch (RedisConnectionException ex)
        {
            _logger.LogWarning(ex, "Redis unavailable for marking {EventId} as processed", eventId);
        }
    }
}
