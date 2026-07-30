namespace RankFlow.Ingestion.Api.Configuration;

public class KafkaSettings
{
    public string BootstrapServers { get; set; } = "localhost:9092";
    public string Topic { get; set; } = "rankflow.events.v1";
    public int RetryMaxAttempts { get; set; } = 3;
    public int RetryBackoffMs { get; set; } = 500;
}
