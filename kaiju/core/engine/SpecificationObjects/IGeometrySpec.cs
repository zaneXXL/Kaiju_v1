// ============================================================
// Kaiju LCEM — Physics Specification Object Interface
// Core of the Deterministic Design Engine (Noyron-style)
//
// Every geometry request in Kaiju must flow through a
// Specification Object. This guarantees physical validity
// before any voxel computation begins.
//
// Author: ZaneOmotoye / Mantiz
// ============================================================

namespace Kaiju.Engine.Specifications;

/// <summary>
/// Base interface for all Kaiju Specification Objects.
/// Implementing a spec enforces the physical rules contract
/// before the geometry engine is invoked.
/// </summary>
public interface IGeometrySpec
{
    /// <summary>
    /// Unique identifier for this specification instance.
    /// </summary>
    string SpecId { get; }

    /// <summary>
    /// Human-readable name of this specification.
    /// </summary>
    string Name { get; set; }

    /// <summary>
    /// The engineering domain of this specification.
    /// </summary>
    SpecDomain Domain { get; }

    /// <summary>
    /// Validate the specification against physical laws.
    /// Throws KaijuSpecValidationException if invalid.
    /// Returns ValidationResult with warnings if concerns exist.
    /// </summary>
    ValidationResult Validate();

    /// <summary>
    /// Whether this spec requires a structural FEA run.
    /// </summary>
    bool RequiresStructural { get; }

    /// <summary>
    /// Whether this spec requires a CFD fluid flow run.
    /// </summary>
    bool RequiresFluid { get; }

    /// <summary>
    /// Whether this spec requires a thermal simulation run.
    /// </summary>
    bool RequiresThermal { get; }

    /// <summary>
    /// Get all boundary conditions for solver setup.
    /// </summary>
    IReadOnlyList<BoundaryCondition> BoundaryConditions { get; }

    /// <summary>
    /// Convert spec to a JSON string for serialization to Caspian AI / logging.
    /// </summary>
    string ToJson();
}

/// <summary>
/// Engineering domains supported by Kaiju's deterministic engine.
/// </summary>
public enum SpecDomain
{
    Structural,
    Thermal,
    HeatExchanger,
    Aerodynamic,
    Propulsion,
    Lattice,
    Acoustic,
    Electromagnetic,
    MedicalImplant,
    MultiMaterial,
    Assembly,
    Custom
}

/// <summary>
/// Result of validating a specification object.
/// </summary>
public record ValidationResult(
    bool IsValid,
    IReadOnlyList<string> Errors,
    IReadOnlyList<string> Warnings
)
{
    public static ValidationResult Ok() =>
        new(true, Array.Empty<string>(), Array.Empty<string>());

    public static ValidationResult Fail(params string[] errors) =>
        new(false, errors, Array.Empty<string>());

    public static ValidationResult Warn(string warning) =>
        new(true, Array.Empty<string>(), new[] { warning });
}

/// <summary>
/// A physics boundary condition for solver setup.
/// </summary>
public record BoundaryCondition(
    string Type,          // "fixed", "force", "pressure", "temperature", "velocity_inlet"
    string FaceId,        // Which face/surface this applies to
    float[] Values,       // [Fx, Fy, Fz] for force, [T] for temperature, etc.
    string Unit           // "N", "Pa", "K", "m/s"
);

/// <summary>
/// Exception thrown when a spec fails physical validation.
/// </summary>
public class KaijuSpecValidationException : Exception
{
    public IReadOnlyList<string> ValidationErrors { get; }

    public KaijuSpecValidationException(IReadOnlyList<string> errors)
        : base($"Specification validation failed: {string.Join("; ", errors)}")
    {
        ValidationErrors = errors;
    }
}
