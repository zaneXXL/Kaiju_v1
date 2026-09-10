using System.Text.Json;

namespace Kaiju.Engine.RuleEngine;

/// <summary>
/// Engineering material properties used by the deterministic rule engine.
/// The database loads data/standards/MaterialDatabase.json when present and
/// falls back to conservative built-in values so the core remains buildable.
/// </summary>
public sealed record MaterialProperties(
    string Name,
    float DensityKgM3,
    float YoungsModulusGPa,
    float YieldStrengthMPa,
    float ThermalConductivityWPerMK,
    string PrintMethod,
    float MaxServiceTempK = 500f,
    IReadOnlyList<string>? CompatiblePrintMethods = null
)
{
    public IReadOnlyList<string> PrintMethods =>
        CompatiblePrintMethods is { Count: > 0 }
            ? CompatiblePrintMethods
            : new[] { PrintMethod };
}

public sealed class MaterialDatabase
{
    private readonly Dictionary<string, MaterialProperties> _materials = new(StringComparer.OrdinalIgnoreCase);

    public MaterialDatabase(string? jsonPath = null)
    {
        SeedDefaults();
        TryLoadJson(jsonPath ?? ResolveDefaultPath());
    }

    public int Count => _materials.Values.DistinctBy(m => m.Name).Count();

    public IReadOnlyCollection<MaterialProperties> All =>
        _materials.Values.DistinctBy(m => m.Name).ToArray();

    public MaterialProperties Get(string? key)
    {
        if (!string.IsNullOrWhiteSpace(key))
        {
            var trimmed = key.Trim();
            if (_materials.TryGetValue(trimmed, out var material))
                return material;
            if (_materials.TryGetValue(NormalizeKey(trimmed), out material))
                return material;
        }

        return _materials["aluminum_6061"];
    }

    private void Add(string key, MaterialProperties material, params string[] aliases)
    {
        _materials[key] = material;
        _materials[NormalizeKey(key)] = material;
        _materials[NormalizeKey(material.Name)] = material;
        foreach (var alias in aliases)
            _materials[NormalizeKey(alias)] = material;
    }

    private void SeedDefaults()
    {
        Add("aluminum_6061", new("Aluminum 6061", 2700f, 69f, 276f, 167f, "CNC", 423f), "aluminum", "6061");
        Add("alsi10mg", new("AlSi10Mg", 2670f, 70f, 230f, 150f, "LPBF", 573f), "AlSi10Mg");
        Add("ti6al4v", new("Ti-6Al-4V", 4430f, 114f, 880f, 6.7f, "LPBF", 673f), "titanium_ti64", "Ti6Al4V");
        Add("inconel_718", new("Inconel 718", 8190f, 200f, 1030f, 11.4f, "LPBF", 973f), "Inconel718");
        Add("ss316l", new("Stainless Steel 316L", 8000f, 193f, 290f, 16.2f, "LPBF", 873f), "316L");
        Add("grcop_42", new("GRCop-42", 8900f, 115f, 330f, 330f, "LPBF", 873f), "GRCop42");
        Add("carbon_peek", new("Carbon Fiber PEEK", 1380f, 12f, 115f, 0.7f, "FDM", 533f), "CF-PEEK");
        Add("petg", new("PETG", 1270f, 2.1f, 50f, 0.2f, "FDM", 353f));
        Add("abs", new("ABS", 1040f, 2.1f, 40f, 0.17f, "FDM", 368f));
        Add("pla", new("PLA", 1240f, 3.5f, 55f, 0.13f, "FDM", 333f));
    }

    private void TryLoadJson(string? path)
    {
        if (string.IsNullOrWhiteSpace(path) || !File.Exists(path))
            return;

        using var document = JsonDocument.Parse(File.ReadAllText(path));
        if (!document.RootElement.TryGetProperty("materials", out var materials) || materials.ValueKind != JsonValueKind.Array)
            return;

        foreach (var item in materials.EnumerateArray())
        {
            var key = GetString(item, "key", GetString(item, "id", ""));
            if (string.IsNullOrWhiteSpace(key))
                continue;

            var name = GetString(item, "name", key);
            var printMethods = GetStringArray(item, "print_methods");
            var primaryPrint = printMethods.Count > 0
                ? printMethods[0]
                : GetString(item, "print_method", "CNC");
            var material = new MaterialProperties(
                name,
                GetFloat(item, "density_kg_m3", 1000f),
                GetFloat(item, "youngs_modulus_gpa", 1f),
                GetFloat(item, "yield_strength_mpa", 20f),
                GetFloat(item, "thermal_conductivity_w_mk", 0.2f),
                primaryPrint,
                GetFloat(item, "max_temp_k", 350f),
                printMethods
            );

            var aliases = GetStringArray(item, "aliases").ToArray();
            Add(key, material, aliases);
        }
    }

    private static string ResolveDefaultPath()
    {
        var candidates = new[]
        {
            Path.Combine(AppContext.BaseDirectory, "data", "standards", "MaterialDatabase.json"),
            Path.Combine(Directory.GetCurrentDirectory(), "data", "standards", "MaterialDatabase.json"),
            Path.Combine(Directory.GetCurrentDirectory(), "kaiju", "data", "standards", "MaterialDatabase.json"),
        };

        foreach (var candidate in candidates)
        {
            if (File.Exists(candidate))
                return candidate;
        }

        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir is not null)
        {
            var candidate = Path.Combine(dir.FullName, "data", "standards", "MaterialDatabase.json");
            if (File.Exists(candidate))
                return candidate;
            candidate = Path.Combine(dir.FullName, "kaiju", "data", "standards", "MaterialDatabase.json");
            if (File.Exists(candidate))
                return candidate;
            dir = dir.Parent;
        }

        return candidates[0];
    }

    private static string NormalizeKey(string value)
    {
        var chars = value
            .Trim()
            .ToLowerInvariant()
            .Where(char.IsLetterOrDigit)
            .ToArray();
        return new string(chars);
    }

    private static string GetString(JsonElement item, string property, string fallback)
    {
        return item.TryGetProperty(property, out var value) && value.ValueKind == JsonValueKind.String
            ? value.GetString() ?? fallback
            : fallback;
    }

    private static float GetFloat(JsonElement item, string property, float fallback)
    {
        if (!item.TryGetProperty(property, out var value))
            return fallback;
        if (value.ValueKind == JsonValueKind.Number && value.TryGetSingle(out var number))
            return number;
        if (value.ValueKind == JsonValueKind.String && float.TryParse(value.GetString(), out number))
            return number;
        return fallback;
    }

    private static List<string> GetStringArray(JsonElement item, string property)
    {
        if (!item.TryGetProperty(property, out var value) || value.ValueKind != JsonValueKind.Array)
            return new List<string>();
        return value.EnumerateArray()
            .Where(entry => entry.ValueKind == JsonValueKind.String)
            .Select(entry => entry.GetString() ?? "")
            .Where(entry => !string.IsNullOrWhiteSpace(entry))
            .ToList();
    }
}

public sealed record FluidProperties(
    string Name,
    float DensityKgPerLitre,
    float SpecificHeatJPerKgK,
    float DynamicViscosityPas
);

public sealed class FluidDatabase
{
    private readonly Dictionary<string, FluidProperties> _fluids = new(StringComparer.OrdinalIgnoreCase)
    {
        ["water"] = new("Water", 0.997f, 4184f, 0.001f),
        ["oil"] = new("Light Oil", 0.86f, 1900f, 0.05f),
        ["air"] = new("Air", 0.001225f, 1005f, 0.0000181f),
        ["co2"] = new("CO2", 0.00198f, 844f, 0.0000148f),
        ["ethanol"] = new("Ethanol", 0.789f, 2440f, 0.0012f),
        ["glycol"] = new("Ethylene Glycol", 1.11f, 2380f, 0.016f),
    };

    public FluidProperties Get(string? key)
    {
        if (!string.IsNullOrWhiteSpace(key) && _fluids.TryGetValue(key.Trim(), out var fluid))
            return fluid;
        return _fluids["water"];
    }
}
