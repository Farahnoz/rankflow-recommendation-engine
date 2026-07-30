namespace RankFlow.Ingestion.Api.Configuration;

public class RedisSettings
{
    public string ConnectionString { get; set; } = "localhost:6379";
    public string InstanceName { get; set; } = "rankflow";
}
