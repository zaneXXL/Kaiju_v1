using System.Text.Json;

namespace Kaiju.Server;

public sealed record DesignHistoryStep(int Index, string CommandType, string ShapeId, string PayloadJson, DateTimeOffset TimestampUtc);

public sealed class DesignHistory
{
    private readonly List<DesignHistoryStep> _steps = new();

    public IReadOnlyList<DesignHistoryStep> Steps => _steps;

    public DesignHistoryStep Append(string commandType, string shapeId, object? payload = null)
    {
        var json = payload is null ? "{}" : JsonSerializer.Serialize(payload);
        var step = new DesignHistoryStep(_steps.Count + 1, commandType, shapeId, json, DateTimeOffset.UtcNow);
        _steps.Add(step);
        return step;
    }

    public IReadOnlyList<DesignHistoryStep> RewindTo(int index)
    {
        if (index < 0)
        {
            index = 0;
        }
        if (index < _steps.Count)
        {
            _steps.RemoveRange(index, _steps.Count - index);
        }
        return _steps;
    }

    public string ToJson()
    {
        return JsonSerializer.Serialize(_steps, new JsonSerializerOptions { WriteIndented = true });
    }
}
