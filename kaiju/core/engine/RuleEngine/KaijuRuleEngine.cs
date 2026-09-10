// ============================================================
// Kaiju LCEM — Rule Engine
// The deterministic physics validation layer
// Sits between Caspian AI and the geometry primitives.
// No AI can override these rules.
//
// Author: ZaneOmotoye / Mantiz
// ============================================================

namespace Kaiju.Engine.RuleEngine;

using Kaiju.Engine.Specifications;
using Microsoft.Extensions.Logging.Abstractions;

/// <summary>
/// The Kaiju Rule Engine enforces physical laws on all specification objects.
/// It derives constrained parameters (min wall thickness, required surface area, etc.)
/// from fundamental material science and fluid/thermal physics.
///
/// This is the Noyron-equivalent deterministic core.
/// No AI can bypass this layer. All geometry is physically verified.
/// </summary>
public class KaijuRuleEngine
{
    private readonly MaterialDatabase _materials;
    private readonly FluidDatabase _fluids;
    private readonly ILogger<KaijuRuleEngine> _logger;

    public KaijuRuleEngine()
        : this(new MaterialDatabase(), new FluidDatabase(), NullLogger<KaijuRuleEngine>.Instance)
    {
    }

    public KaijuRuleEngine(
        MaterialDatabase materials,
        FluidDatabase fluids,
        ILogger<KaijuRuleEngine> logger)
    {
        _materials = materials;
        _fluids = fluids;
        _logger = logger;
    }

    /// <summary>Derive nozzle, impeller, manifold, and propulsion duct constraints.</summary>
    public void DerivePropulsionParameters(PropulsionSpec spec)
    {
        var mat = _materials.Get(spec.Material);
        var pressureDelta = MathF.Max(spec.ChamberPressurePa - spec.AmbientPressurePa, 1f);
        var allowableStressPa = mat.YieldStrengthMPa * 1e6f / MathF.Max(spec.SafetyFactor, 1.0f);

        var throatRadiusM = MathF.Max(spec.ThroatDiameterMM, 0.1f) / 2000f;
        var hoopWallM = pressureDelta * throatRadiusM / MathF.Max(allowableStressPa, 1f);
        spec.DerivedMinWallThicknessMM = MathF.Max(ManufacturingMinimumMM(mat), hoopWallM * 1000f);

        var gamma = spec.WorkingFluid.Equals("air", StringComparison.OrdinalIgnoreCase) ? 1.4f : 1.25f;
        var gasConstant = spec.WorkingFluid.Equals("air", StringComparison.OrdinalIgnoreCase) ? 287f : 355f;
        var chokedMassFlux = spec.ChamberPressurePa / MathF.Sqrt(gasConstant * MathF.Max(spec.InletTemperatureK, 1f))
            * MathF.Sqrt(gamma)
            * MathF.Pow(2f / (gamma + 1f), (gamma + 1f) / (2f * (gamma - 1f)));
        var throatAreaM2 = spec.MassFlowKgSec / MathF.Max(chokedMassFlux, 0.001f);
        spec.DerivedThroatAreaMM2 = MathF.Max(throatAreaM2 * 1_000_000f, MathF.PI * MathF.Pow(spec.ThroatDiameterMM / 2f, 2f));

        var pressureRatio = MathF.Max(spec.ChamberPressurePa / MathF.Max(spec.AmbientPressurePa, 1f), 1.01f);
        spec.DerivedExpansionRatio = MathF.Max(1.2f, MathF.Min(25f, MathF.Pow(pressureRatio, 0.28f)));
        spec.DerivedCoolingChannelDiameterMM = MathF.Max(1.0f, spec.InletDiameterMM / MathF.Max(spec.CoolingChannelCount * 4f, 1f));

        _logger.LogInformation(
            "Propulsion rule derivation: Material={Material}, MinWall={Wall:F2}mm, ThroatArea={Area:F1}mm2, Expansion={Expansion:F2}",
            spec.Material, spec.DerivedMinWallThicknessMM, spec.DerivedThroatAreaMM2, spec.DerivedExpansionRatio);
    }

    /// <summary>Derive aerodynamic coefficients and printable skin limits.</summary>
    public void DeriveAerodynamicParameters(AerodynamicSpec spec)
    {
        var mat = _materials.Get(spec.Material);
        spec.DerivedDynamicPressurePa = 0.5f * spec.AirDensityKgM3 * spec.VelocityMS * spec.VelocityMS;
        var denominator = MathF.Max(spec.DerivedDynamicPressurePa * spec.ReferenceAreaM2, 0.001f);
        spec.DerivedTargetLiftCoefficient = spec.TargetLiftN / denominator;
        spec.DerivedMaxDragCoefficient = spec.MaxDragN > 0 ? spec.MaxDragN / denominator : 0f;

        var pressureSkinM = spec.DerivedDynamicPressurePa * (spec.ChordMM / 2000f) / MathF.Max(mat.YieldStrengthMPa * 1e6f / 2f, 1f);
        spec.DerivedMinSkinThicknessMM = MathF.Max(ManufacturingMinimumMM(mat), pressureSkinM * 1000f);

        _logger.LogInformation(
            "Aerodynamic rule derivation: q={Q:F1}Pa, CLtarget={Cl:F3}, CDmax={Cd:F3}, skin={Skin:F2}mm",
            spec.DerivedDynamicPressurePa, spec.DerivedTargetLiftCoefficient, spec.DerivedMaxDragCoefficient, spec.DerivedMinSkinThicknessMM);
    }

    /// <summary>Clamp lattice density, cell size, and feature size to manufacturable limits.</summary>
    public void DeriveLatticeParameters(LatticeSpec spec)
    {
        var mat = _materials.Get(spec.Material);
        var minFeature = MathF.Max(spec.MinFeatureMM, ManufacturingMinimumMM(mat));
        var density = ClampVolumeFraction(spec.TargetRelativeDensity);

        spec.DerivedBeamRadiusMM = MathF.Max(spec.BeamRadiusMM, minFeature / 2f);
        spec.DerivedWallThicknessMM = MathF.Max(spec.WallThicknessMM, minFeature);
        spec.DerivedCellSizeMM = MathF.Max(spec.CellSizeMM, spec.DerivedBeamRadiusMM * 4.5f);
        spec.DerivedPorosityFraction = 1f - density;

        _logger.LogInformation(
            "Lattice rule derivation: topology={Topology}, density={Density:F2}, cell={Cell:F2}mm, beam={Beam:F2}mm",
            spec.Topology, density, spec.DerivedCellSizeMM, spec.DerivedBeamRadiusMM);
    }

    /// <summary>Derive porous implant constraints for osseointegration and stiffness matching.</summary>
    public void DeriveMedicalImplantParameters(MedicalImplantSpec spec)
    {
        var mat = _materials.Get(spec.Material);
        var porosity = Math.Clamp(spec.TargetPorosityFraction, 0.2f, 0.85f);
        var relativeDensity = 1f - porosity;
        var poreSizeMM = spec.PoreSizeMicron / 1000f;
        var mfgMin = ManufacturingMinimumMM(mat);

        spec.DerivedTargetRelativeDensity = relativeDensity;
        spec.DerivedMinStrutDiameterMM = MathF.Max(mfgMin, poreSizeMM * 0.22f);
        spec.DerivedCellSizeMM = MathF.Max(poreSizeMM + spec.DerivedMinStrutDiameterMM, spec.DerivedMinStrutDiameterMM * 4f);
        spec.DerivedAllowableStressMPa = mat.YieldStrengthMPa / MathF.Max(spec.SafetyFactor, 1f);

        _logger.LogInformation(
            "Medical implant rule derivation: Material={Material}, Porosity={Porosity:F2}, Cell={Cell:F2}mm, Allowable={Stress:F1}MPa",
            spec.Material, porosity, spec.DerivedCellSizeMM, spec.DerivedAllowableStressMPa);
    }

    /// <summary>Derive resonator lengths, perforation size, and open-area ratio.</summary>
    public void DeriveAcousticParameters(AcousticSpec spec)
    {
        spec.DerivedQuarterWaveLengthMM = spec.SoundSpeedMS / MathF.Max(4f * spec.TargetFrequencyHz, 0.001f) * 1000f;
        spec.DerivedChamberLengthMM = MathF.Min(spec.LengthMM / MathF.Max(spec.ChamberCount, 1), spec.DerivedQuarterWaveLengthMM);
        spec.DerivedOpenAreaRatio = Math.Clamp(spec.PorosityFraction, 0.03f, 0.65f);
        spec.DerivedPerforationDiameterMM = MathF.Max(1.0f, MathF.Sqrt(spec.CrossSectionAreaCM2 * 100f * spec.DerivedOpenAreaRatio / MathF.Max(spec.ChamberCount, 1)) * 0.12f);

        _logger.LogInformation(
            "Acoustic rule derivation: f={Frequency:F0}Hz, quarterWave={Wave:F1}mm, chamber={Chamber:F1}mm, openArea={OpenArea:F2}",
            spec.TargetFrequencyHz, spec.DerivedQuarterWaveLengthMM, spec.DerivedChamberLengthMM, spec.DerivedOpenAreaRatio);
    }

    /// <summary>
    /// Derive all constrained parameters for any supported Phase 2 specification.
    /// This is the single deterministic gate Caspian must call before geometry.
    /// </summary>
    public void DeriveParameters(IGeometrySpec spec)
    {
        var validation = spec.Validate();
        if (!validation.IsValid)
            throw new KaijuSpecValidationException(validation.Errors);

        switch (spec)
        {
            case StructuralSpec structural:
                DeriveStructuralParameters(structural);
                break;
            case HeatExchangerSpec heatExchanger:
                DeriveHeatExchangerParameters(heatExchanger);
                break;
            case PropulsionSpec propulsion:
                DerivePropulsionParameters(propulsion);
                break;
            case AerodynamicSpec aerodynamic:
                DeriveAerodynamicParameters(aerodynamic);
                break;
            case LatticeSpec lattice:
                DeriveLatticeParameters(lattice);
                break;
            case MedicalImplantSpec implant:
                DeriveMedicalImplantParameters(implant);
                break;
            case AcousticSpec acoustic:
                DeriveAcousticParameters(acoustic);
                break;
            default:
                throw new NotSupportedException($"Unsupported specification type: {spec.GetType().Name}");
        }
    }

    // ══════════════════════════════════════════════════════════
    // STRUCTURAL RULES
    // ══════════════════════════════════════════════════════════

    /// <summary>
    /// Derive all constrained parameters for a StructuralSpec.
    /// Must be called before passing spec to geometry generator.
    /// </summary>
    public void DeriveStructuralParameters(StructuralSpec spec)
    {
        var mat = _materials.Get(spec.Material);

        // Rule 1: Min wall thickness from material yield strength + safety factor
        // σ_allowable = YieldStrength / SafetyFactor
        // For a thin-walled pressure vessel: t_min = (P * r) / (σ_allowable)
        // For structural parts without pressure: minimum manufacturability limit
        float yieldStrengthMPa = mat.YieldStrengthMPa;
        float allowableStressMPa = yieldStrengthMPa / spec.SafetyFactor;

        spec.DerivedMaxAllowableStressMPa = allowableStressMPa;

        // Minimum wall = max(manufacturing limit, structural minimum)
        float manufacturingMinMM = mat.PrintMethod switch
        {
            "LPBF" => 0.3f,   // Laser Powder Bed Fusion minimum wall
            "FDM"  => 1.2f,   // Filament deposition minimum
            "CNC"  => 0.5f,   // CNC minimum feature
            _      => 0.5f
        };

        float structuralMinMM = (spec.MaxLoadN / (allowableStressMPa * 1e6f)) * 1000f;
        spec.DerivedMinWallThicknessMM = MathF.Max(manufacturingMinMM, structuralMinMM);

        _logger.LogInformation(
            "Structural rule derivation: Material={Material}, AllowableStress={Stress}MPa, MinWall={Wall}mm",
            spec.Material, allowableStressMPa, spec.DerivedMinWallThicknessMM);
    }

    // ══════════════════════════════════════════════════════════
    // HEAT EXCHANGER RULES
    // ══════════════════════════════════════════════════════════

    /// <summary>
    /// Derive all constrained parameters for a HeatExchangerSpec.
    /// Applies thermodynamics, heat transfer, and pressure vessel rules.
    /// </summary>
    public void DeriveHeatExchangerParameters(HeatExchangerSpec spec)
    {
        var mat = _materials.Get(spec.Material);
        var hotFluid = _fluids.Get(spec.HotFluid);
        var coldFluid = _fluids.Get(spec.ColdFluid);

        // ── Rule 1: Heat Duty (Q) ─────────────────────────────
        // Q = ṁ * Cp * ΔT  (using hot side)
        float hotDensityKgL = hotFluid.DensityKgPerLitre;
        float hotMassFlowKgSec = spec.HotFlowRateLitreSec * hotDensityKgL;
        float deltaT_hot = spec.HotInletTempK - spec.HotOutletTempK;
        float Q_watts = hotMassFlowKgSec * hotFluid.SpecificHeatJPerKgK * deltaT_hot;

        spec.DerivedHeatDutyW = Q_watts;
        _logger.LogInformation("Heat duty Q = {Q:F1} W", Q_watts);

        // ── Rule 2: Required Surface Area ─────────────────────
        // Q = U * A * LMTD
        // LMTD = (ΔT1 - ΔT2) / ln(ΔT1/ΔT2)  [counter-flow]
        float deltaT1 = spec.HotInletTempK - spec.ColdOutletTempK;
        float deltaT2 = spec.HotOutletTempK - spec.ColdInletTempK;

        float lmtd = (MathF.Abs(deltaT1 - deltaT2) < 0.01f)
            ? deltaT1
            : (deltaT1 - deltaT2) / MathF.Log(deltaT1 / deltaT2);

        // Overall heat transfer coefficient U (W/m²K)
        float U = EstimateHeatTransferCoefficient(spec.HotFluid, spec.ColdFluid, mat);

        float requiredAreaM2 = Q_watts / (U * lmtd);
        spec.DerivedRequiredSurfaceAreaCM2 = requiredAreaM2 * 10_000f; // m² → cm²

        _logger.LogInformation("Required surface area: {Area:F1} cm² (LMTD={LMTD:F1}K, U={U}W/m²K)",
            spec.DerivedRequiredSurfaceAreaCM2, lmtd, U);

        // ── Rule 3: Min Channel Diameter (Re > 2300 for turbulent) ──
        // Re = ρ * v * D / μ > 2300 (turbulent flow for heat transfer)
        // For given flow rate Q: D_min = sqrt(4 * Q / (π * v_max))
        float viscosity = hotFluid.DynamicViscosityPas;
        float density = hotDensityKgL * 1000f; // kg/m³
        float flowRateM3Sec = spec.HotFlowRateLitreSec / 1000f;

        // Minimum diameter for turbulent flow (Re = 3000)
        float minDiameterM = MathF.Sqrt(4f * flowRateM3Sec * density / (MathF.PI * 3000f * viscosity));
        spec.DerivedMinChannelDiameterMM = MathF.Max(minDiameterM * 1000f, 0.5f); // min 0.5mm (LPBF limit)

        _logger.LogInformation("Min channel diameter: {D:F2}mm", spec.DerivedMinChannelDiameterMM);

        // ── Rule 4: Min Wall Thickness (Pressure Vessel) ──────
        // Thin-wall cylinder: t = (P * r) / (σ_allowable)
        float allowableStressPa = (mat.YieldStrengthMPa * 1e6f) / 2.5f; // 2.5 safety factor for pressure vessels
        float channelRadiusM = spec.DerivedMinChannelDiameterMM / 2000f;
        float pressureWallM = (spec.MaxOperatingPressurePa * channelRadiusM) / allowableStressPa;

        // Add manufacturing minimum
        float mfgMin = mat.PrintMethod == "LPBF" ? 0.3f : 0.5f;
        spec.DerivedMinWallThicknessMM = MathF.Max(pressureWallM * 1000f, mfgMin);

        _logger.LogInformation("Min wall thickness: {W:F2}mm", spec.DerivedMinWallThicknessMM);
    }

    // ══════════════════════════════════════════════════════════
    // SOLVER CONVERGENCE EVALUATION
    // ══════════════════════════════════════════════════════════

    /// <summary>
    /// Evaluate whether a candidate design meets the spec's targets.
    /// Returns a verdict with correction parameters if it fails.
    /// </summary>
    public ConvergenceVerdict Evaluate(
        IGeometrySpec spec,
        FEAResult? feaResult,
        CFDResult? cfdResult)
    {
        var failureReasons = new List<string>();
        var corrections = new Dictionary<string, float>();

        if (spec is StructuralSpec structSpec && feaResult is not null)
        {
            // Check 1: von Mises stress must be < allowable
            if (feaResult.MaxVonMisesMPa > structSpec.DerivedMaxAllowableStressMPa)
            {
                float overshoot = feaResult.MaxVonMisesMPa / structSpec.DerivedMaxAllowableStressMPa;
                failureReasons.Add($"Max stress {feaResult.MaxVonMisesMPa:F1}MPa exceeds allowable {structSpec.DerivedMaxAllowableStressMPa:F1}MPa (ratio: {overshoot:F2})");
                corrections["wall_thickness_delta_mm"] = overshoot * 0.5f; // thicken by overshoot-proportional amount
            }

            // Check 2: Maximum displacement must be within limit
            if (feaResult.MaxDisplacementMM > structSpec.MaxDisplacementMM)
            {
                failureReasons.Add($"Max displacement {feaResult.MaxDisplacementMM:F2}mm exceeds limit {structSpec.MaxDisplacementMM:F2}mm");
                corrections["stiffness_increase_factor"] = feaResult.MaxDisplacementMM / structSpec.MaxDisplacementMM;
            }
        }

        if (spec is HeatExchangerSpec hxSpec && cfdResult is not null)
        {
            // Check 3: Pressure drop must be within limit
            if (cfdResult.PressureDropPa > hxSpec.MaxPressureDropPa)
            {
                float ratio = cfdResult.PressureDropPa / hxSpec.MaxPressureDropPa;
                failureReasons.Add($"Pressure drop {cfdResult.PressureDropPa:F0}Pa exceeds limit {hxSpec.MaxPressureDropPa:F0}Pa");
                corrections["channel_diameter_delta_mm"] = +ratio * 0.5f; // widen channels
            }

            // Check 4: Thermal duty must be achieved
            if (cfdResult.HeatTransferRateW < hxSpec.DerivedHeatDutyW * 0.95f) // 5% tolerance
            {
                float deficit = hxSpec.DerivedHeatDutyW / cfdResult.HeatTransferRateW;
                failureReasons.Add($"Heat transfer {cfdResult.HeatTransferRateW:F0}W below target {hxSpec.DerivedHeatDutyW:F0}W");
                corrections["surface_area_multiplier"] = deficit; // scale up geometry to add surface area
            }
        }

        if (spec is PropulsionSpec propSpec)
        {
            var mat = _materials.Get(propSpec.Material);
            if (cfdResult is not null && cfdResult.MaxWallTempK > mat.MaxServiceTempK)
            {
                failureReasons.Add($"Wall temperature {cfdResult.MaxWallTempK:F0}K exceeds {mat.Name} service temperature {mat.MaxServiceTempK:F0}K");
                corrections["cooling_channel_diameter_delta_mm"] = 0.5f;
                corrections["wall_temperature_margin_factor"] = cfdResult.MaxWallTempK / MathF.Max(mat.MaxServiceTempK, 1f);
            }
            if (feaResult is not null)
                EvaluateStressAndDisplacement(propSpec.DerivedMinWallThicknessMM, mat.YieldStrengthMPa / MathF.Max(propSpec.SafetyFactor, 1f), feaResult, failureReasons, corrections);
        }

        if (spec is AerodynamicSpec aeroSpec && cfdResult is not null)
        {
            var dragN = cfdResult.DragCoefficient * aeroSpec.DerivedDynamicPressurePa * aeroSpec.ReferenceAreaM2;
            if (aeroSpec.MaxDragN > 0f && dragN > aeroSpec.MaxDragN)
            {
                failureReasons.Add($"Drag {dragN:F1}N exceeds limit {aeroSpec.MaxDragN:F1}N");
                corrections["drag_reduction_factor"] = dragN / aeroSpec.MaxDragN;
            }
        }

        if (spec is LatticeSpec latticeSpec && feaResult is not null)
        {
            var mat = _materials.Get(latticeSpec.Material);
            EvaluateStressAndDisplacement(
                latticeSpec.DerivedWallThicknessMM,
                mat.YieldStrengthMPa / MathF.Max(latticeSpec.SafetyFactor, 1f),
                feaResult,
                failureReasons,
                corrections);
        }

        if (spec is MedicalImplantSpec implantSpec && feaResult is not null)
        {
            EvaluateStressAndDisplacement(
                implantSpec.DerivedMinStrutDiameterMM,
                implantSpec.DerivedAllowableStressMPa,
                feaResult,
                failureReasons,
                corrections);
        }

        if (spec is AcousticSpec acousticSpec && cfdResult is not null && acousticSpec.FlowRateLitreSec > 0f)
        {
            if (cfdResult.PressureDropPa > acousticSpec.MaxPressureDropPa)
            {
                failureReasons.Add($"Acoustic flow pressure drop {cfdResult.PressureDropPa:F0}Pa exceeds limit {acousticSpec.MaxPressureDropPa:F0}Pa");
                corrections["open_area_ratio_delta"] = 0.05f;
            }
        }

        return new ConvergenceVerdict(
            IsConverged: !failureReasons.Any(),
            FailureReasons: failureReasons,
            CorrectionParameters: corrections
        );
    }

    // ══════════════════════════════════════════════════════════
    // HELPERS
    // ══════════════════════════════════════════════════════════

    private static float ClampVolumeFraction(float requested) => Math.Clamp(requested, 0.15f, 0.85f);

    private static float ManufacturingMinimumMM(MaterialProperties mat)
    {
        var methods = mat.PrintMethods.Select(method => method.Trim().ToUpperInvariant()).ToArray();
        if (methods.Any(method => method is "LPBF" or "SLM" or "DMLS" or "EBM"))
            return 0.3f;
        if (methods.Any(method => method is "SLA" or "SLS" or "MJF"))
            return 0.6f;
        if (methods.Any(method => method is "FDM" or "FFF"))
            return 1.2f;
        if (methods.Any(method => method is "CNC" or "CASTING" or "FORGING"))
            return 0.5f;
        return 0.8f;
    }

    private static void EvaluateStressAndDisplacement(
        float featureSizeMM,
        float allowableStressMPa,
        FEAResult feaResult,
        List<string> failureReasons,
        Dictionary<string, float> corrections)
    {
        var allowable = MathF.Max(allowableStressMPa, 1f);
        if (feaResult.MaxVonMisesMPa > allowable)
        {
            var overshoot = feaResult.MaxVonMisesMPa / allowable;
            failureReasons.Add($"Max stress {feaResult.MaxVonMisesMPa:F1}MPa exceeds allowable {allowable:F1}MPa (ratio: {overshoot:F2})");
            corrections["wall_thickness_delta_mm"] = MathF.Max(0.2f, featureSizeMM * (overshoot - 1f) * 0.35f);
        }

        if (feaResult.MinSafetyFactor < 1.0f)
        {
            failureReasons.Add($"Minimum safety factor {feaResult.MinSafetyFactor:F2} is below 1.0");
            corrections["safety_factor_recovery"] = 1f / MathF.Max(feaResult.MinSafetyFactor, 0.05f);
        }
    }

    private static float EstimateHeatTransferCoefficient(string hotFluid, string coldFluid, MaterialProperties mat)
    {
        // Approximate overall U values (W/m²K) based on fluid pair
        return (hotFluid, coldFluid) switch
        {
            ("water", "water") => mat.ThermalConductivityWPerMK > 100f ? 2500f : 1800f,
            ("oil",   "water") => 300f,
            ("air",   "water") => 60f,
            ("air",   "air")   => 30f,
            ("CO2",   "water") => 800f,
            _                  => 500f
        };
    }
}

/// <summary>Verdict from the Rule Engine's convergence check.</summary>
public record ConvergenceVerdict(
    bool IsConverged,
    IReadOnlyList<string> FailureReasons,
    IReadOnlyDictionary<string, float> CorrectionParameters
);

/// <summary>Simplified FEA result summary for rule evaluation.</summary>
public record FEAResult(
    float MaxVonMisesMPa,
    float MaxDisplacementMM,
    float MinSafetyFactor,
    string CriticalRegionFaceId
);

/// <summary>Simplified CFD result summary for rule evaluation.</summary>
public record CFDResult(
    float PressureDropPa,
    float HeatTransferRateW,
    float MaxWallTempK,
    float DragCoefficient
);
