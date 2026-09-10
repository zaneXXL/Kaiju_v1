namespace Kaiju.Server;

public sealed record DesignVersionCommit(string Id, string Branch, string Message, string ParentId, DateTimeOffset TimestampUtc);

public sealed class DesignVersionControl
{
    private readonly Dictionary<string, string> _branches = new(StringComparer.OrdinalIgnoreCase)
    {
        ["main"] = string.Empty,
    };
    private readonly Dictionary<string, DesignVersionCommit> _commits = new(StringComparer.OrdinalIgnoreCase);

    public IReadOnlyDictionary<string, string> Branches => _branches;

    public DesignVersionCommit Commit(string branch, string message)
    {
        branch = string.IsNullOrWhiteSpace(branch) ? "main" : branch.Trim();
        if (!_branches.ContainsKey(branch))
        {
            _branches[branch] = _branches.GetValueOrDefault("main", string.Empty);
        }
        var parent = _branches[branch];
        var commit = new DesignVersionCommit($"{branch}_{_commits.Count + 1:00000}", branch, message, parent, DateTimeOffset.UtcNow);
        _commits[commit.Id] = commit;
        _branches[branch] = commit.Id;
        return commit;
    }

    public string Branch(string name, string fromBranch = "main")
    {
        name = string.IsNullOrWhiteSpace(name) ? $"branch_{_branches.Count + 1}" : name.Trim();
        _branches[name] = _branches.GetValueOrDefault(fromBranch, string.Empty);
        return _branches[name];
    }

    public IReadOnlyList<DesignVersionCommit> Log(string branch = "main")
    {
        var commits = new List<DesignVersionCommit>();
        var current = _branches.GetValueOrDefault(branch, string.Empty);
        while (!string.IsNullOrWhiteSpace(current) && _commits.TryGetValue(current, out var commit))
        {
            commits.Add(commit);
            current = commit.ParentId;
        }
        return commits;
    }
}
