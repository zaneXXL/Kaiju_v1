// ============================================================
// Kaiju LCEM — Heat Exchanger Specification Object
// Physics-first thermal engineering design
//
// Covers: Shell-and-tube, plate, gyroid/TPMS, helix, fin-and-tube,
// regenerative cooling (aerospace), PCB thermal management
//
// Author: ZaneOmotoye / Mantiz
// ============================================================

using System.Text.Json;

namespace Kaiju.Engine.Specifications;

/// <summary>
/// Specification for heat exchanger geometry generation.
/// The Rule Engine derives required surface area, channel diameter,
/// wall thickness from the physical targets before generating any geometry.
/// </summary>
public class HeatExchangerSpec : IGeometrySpec
{
    public string SpecId { get; } = Guid.NewGuid().ToString("N")[..12];
    public string Name { get; set; } = "HeatExchanger";
    public SpecDomain Domain => SpecDomain.HeatExchanger;

    // ── Thermal Inputs ─────────────────────────────────────────

    /// <summary>Hot fluid inlet temperature (Kelvin).</summary>
    public float HotInletTempK { get; set; } = 373f;  // 100°C

    /// <summary>Hot fluid outlet temperature target (Kelvin).</summary>
    public float HotOutletTempK { get; set; } = 323f;  // 50°C

    /// <summary>Cold fluid inlet temperature (Kelvin).</summary>
    public float ColdInletTempK { get; set; } = 293f;  // 20°C

    /// <summary>Cold fluid outlet temperature target (Kelvin).</summary>
    public float ColdOutletTempK { get; set; } = 333f;  // 60°C

    /// <summary>Hot fluid flow rate (litres/second).</summary>
    public float HotFlowRateLitreSec { get; set; } = 0.5f;

    /// <summary>Cold fluid flow rate (litres/second).</summary>
    public float ColdFlowRateLitreSec { get; set; } = 0.8f;

    // ── Fluid Properties ───────────────────────────────────────

    /// <summary>Hot fluid type. Used to look up Cp, viscosity, thermal conductivity.</summary>
    public string HotFluid { get; set; } = "water";  // "water", "oil", "air", "CO2", "ethanol"

    /// <summary>Cold fluid type.</summary>
    public string ColdFluid { get; set; } = "water";

    // ── Pressure ───────────────────────────────────────────────

    /// <summary>Maximum operating pressure (Pa). Drives min wall thickness.</summary>
    public float MaxOperatingPressurePa { get; set; } = 500_000f;  // 5 bar

    /// <summary>Maximum allowable pressure drop across exchanger (Pa).</summary>
    public float MaxPressureDropPa { get; set; } = 50_000f;  // 0.5 bar

    // ── Geometry Style ─────────────────────────────────────────

    /// <summary>Heat exchanger architecture.</summary>
    public HeatExchangerStyle Style { get; set; } = HeatExchangerStyle.GyroidTPMS;

    /// <summary>TPMS pattern if Style is TPMS-based.</summary>
    public string TpmsPattern { get; set; } = "gyroid";  // "gyroid", "schwarz_p", "diamond", "lidinoid"

    /// <summary>Material of the heat exchanger walls.</summary>
    public string Material { get; set; } = "AlSi10Mg";

    /// <summary>Bounding volume dimensions (mm).</summary>
    public float LengthMM { get; set; } = 150f;
    public float DiameterMM { get; set; } = 80f;

    // ── Derived Constraints (set by Rule Engine) ───────────────

    public float DerivedMinWallThicknessMM { get; internal set; }
    public float DerivedMinChannelDiameterMM { get; internal set; }
    public float DerivedRequiredSurfaceAreaCM2 { get; internal set; }
    public float DerivedHeatDutyW { get; internal set; }

    // ── IGeometrySpec ──────────────────────────────────────────

    public bool RequiresStructural => true;  // Pressure vessel FEA check
    public bool RequiresFluid => true;       // CFD pressure drop validation
    public bool RequiresThermal => true;     // CHT heat transfer validation

    public IReadOnlyList<BoundaryCondition> BoundaryConditions => new List<BoundaryCondition>
    {
        new("velocity_inlet", "hot_inlet",   new[] { HotFlowRateLitreSec / 1000f }, "m3/s"),
        new("velocity_inlet", "cold_inlet",  new[] { ColdFlowRateLitreSec / 1000f }, "m3/s"),
        new("pressure_outlet","hot_outlet",  new[] { 0f }, "Pa"),
        new("pressure_outlet","cold_outlet", new[] { 0f }, "Pa"),
        new("temperature",    "hot_inlet",   new[] { HotInletTempK }, "K"),
        new("temperature",    "cold_inlet",  new[] { ColdInletTempK }, "K"),
    };

    public ValidationResult Validate()
    {
        var errors = new List<string>();
        var warnings = new List<string>();

        if (HotInletTempK <= HotOutletTempK)
            errors.Add($"Hot fluid must cool down: HotInletTempK ({HotInletTempK}K) must be > HotOutletTempK ({HotOutletTempK}K).");

        if (ColdOutletTempK <= ColdInletTempK)
            errors.Add($"Cold fluid must heat up: ColdOutletTempK ({ColdOutletTempK}K) must be > ColdInletTempK ({ColdInletTempK}K).");

        if (HotInletTempK <= ColdOutletTempK)
            errors.Add($"Thermodynamic violation: Hot outlet ({HotOutletTempK}K) must be > Cold inlet ({ColdInletTempK}K). 2nd Law of Thermodynamics violated.");

        if (MaxOperatingPressurePa <= 0)
            errors.Add($"MaxOperatingPressurePa must be positive. Got: {MaxOperatingPressurePa}Pa");

        if (HotFlowRateLitreSec <= 0 || ColdFlowRateLitreSec <= 0)
            errors.Add("Flow rates must be positive.");

        if (LengthMM <= 0 || DiameterMM <= 0)
            errors.Add("Bounding dimensions must be positive.");

        if (MaxOperatingPressurePa > 5_000_000f)
            warnings.Add($"Very high pressure ({MaxOperatingPressurePa / 1e5f:F1} bar) — ensure material is rated for this.");

        return errors.Count > 0
            ? new ValidationResult(false, errors, warnings)
            : new ValidationResult(true, Array.Empty<string>(), warnings);
    }

    public string ToJson() => JsonSerializer.Serialize(this, new JsonSerializerOptions { WriteIndented = true });
}

/// <summary>Supported heat exchanger architectural styles.</summary>
public enum HeatExchangerStyle
{
    GyroidTPMS,         // TPMS-infilled volume (gyroid, schwarz, diamond)
    GyroisTPMS = GyroidTPMS, // Backwards-compatible alias for older serialized specs.
    Helix,              // Helical tube-in-tube (HelixHeatX style)
    PlateAndFin,        // Flat plate + fin channels
    ShellAndTube,       // Traditional shell-and-tube
    PrintedChannel,     // Custom conformal printed channels
    Microchannel        // High-density microchannels (LPBF-focused)
}
