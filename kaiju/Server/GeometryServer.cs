using Grpc.Core;
using Kaiju.Proto;
using NumericVector3 = System.Numerics.Vector3;
using System.Text;
using System.Text.Json;

namespace Kaiju.Server;

public sealed class GeometryServer : KaijuGeometry.KaijuGeometryBase
{
    private readonly GeometryStore _store;
    private readonly CommandDispatcher _dispatcher;
    private readonly ILogger<GeometryServer> _logger;

    public GeometryServer(GeometryStore store, CommandDispatcher dispatcher, ILogger<GeometryServer> logger)
    {
        _store = store;
        _dispatcher = dispatcher;
        _logger = logger;
    }

    public override async Task<ShapeReply> CreateSphere(CreateSphereRequest request, ServerCallContext context)
    {
        var snapshot = await _store.CreateSphereAsync(request.Center.ToNumerics(), request.RadiusMm, request.Label, context.CancellationToken);
        return snapshot.ToProto();
    }

    public override async Task<ShapeReply> CreateBox(CreateBoxRequest request, ServerCallContext context)
    {
        var snapshot = await _store.CreateBoxAsync(
            request.Center.ToNumerics(),
            request.LengthMm,
            request.WidthMm,
            request.DepthMm,
            request.Label,
            context.CancellationToken);
        return snapshot.ToProto();
    }

    public override async Task<ShapeReply> CreateCylinder(CreateCylinderRequest request, ServerCallContext context)
    {
        var snapshot = await _store.CreateCylinderAsync(
            request.Center.ToNumerics(),
            request.RadiusMm,
            request.LengthMm,
            request.Label,
            context.CancellationToken);
        return snapshot.ToProto();
    }

    public override async Task<ShapeReply> ImportMesh(ImportMeshRequest request, ServerCallContext context)
    {
        var snapshot = await _store.ImportMeshAsync(
            request.Path,
            request.Format,
            request.ScaleFactor,
            request.CenterOnOrigin,
            request.TranslationMm.ToNumerics(),
            request.SmoothenMm,
            request.Label,
            context.CancellationToken);
        return snapshot.ToProto();
    }

    public override async Task<ShapeReply> BoolUnion(BoolOperationRequest request, ServerCallContext context)
    {
        var snapshot = await _store.BoolUnionAsync(request.ShapeAId, request.ShapeBId, request.Label, context.CancellationToken);
        return snapshot.ToProto();
    }

    public override async Task<ShapeReply> BoolSubtract(BoolOperationRequest request, ServerCallContext context)
    {
        var snapshot = await _store.BoolSubtractAsync(request.ShapeAId, request.ShapeBId, request.Label, context.CancellationToken);
        return snapshot.ToProto();
    }

    public override async Task<ShapeReply> BoolIntersect(BoolOperationRequest request, ServerCallContext context)
    {
        var snapshot = await _store.BoolIntersectAsync(request.ShapeAId, request.ShapeBId, request.Label, context.CancellationToken);
        return snapshot.ToProto();
    }

    public override async Task<ShapeReply> Offset(OffsetRequest request, ServerCallContext context)
    {
        var snapshot = await _store.OffsetAsync(request.ShapeId, request.DistanceMm, request.Label, context.CancellationToken);
        return snapshot.ToProto();
    }

    public override async Task<ShapeReply> Shell(ShellRequest request, ServerCallContext context)
    {
        var snapshot = await _store.ShellAsync(
            request.ShapeId,
            request.ThicknessMm,
            request.InnerOffsetMm,
            request.OuterOffsetMm,
            request.SmoothInnerMm,
            request.Label,
            context.CancellationToken);
        return snapshot.ToProto();
    }

    public override async Task<ShapeReply> Fillet(FilletRequest request, ServerCallContext context)
    {
        var snapshot = await _store.FilletAsync(request.ShapeId, request.RadiusMm, request.Label, context.CancellationToken);
        return snapshot.ToProto();
    }

    public override async Task<ShapeReply> Smoothen(SmoothenRequest request, ServerCallContext context)
    {
        var snapshot = await _store.SmoothenAsync(request.ShapeId, request.DistanceMm, request.Label, context.CancellationToken);
        return snapshot.ToProto();
    }

    public override async Task<ShapeReply> RenderImplicit(ImplicitRenderRequest request, ServerCallContext context)
    {
        var snapshot = await _store.RenderImplicitAsync(request.Implicit, request.Bounds.ToBBox3(), request.Label, context.CancellationToken);
        return snapshot.ToProto();
    }

    public override async Task<ShapeReply> IntersectImplicit(ImplicitIntersectionRequest request, ServerCallContext context)
    {
        var snapshot = await _store.IntersectImplicitAsync(request.ShapeId, request.Implicit, request.Label, context.CancellationToken);
        return snapshot.ToProto();
    }

    public override async Task<ShapeReply> CreateLattice(CreateLatticeRequest request, ServerCallContext context)
    {
        var snapshot = await _store.CreateLatticeAsync(request.Spheres, request.Beams, request.Label, context.CancellationToken);
        return snapshot.ToProto();
    }

    public override async Task<ShapeReply> CreateGyroid(CreateGyroidRequest request, ServerCallContext context)
    {
        var snapshot = await _store.CreateGyroidAsync(request, context.CancellationToken);
        return snapshot.ToProto();
    }

    public override async Task<ExportReply> ExportSTL(ExportRequest request, ServerCallContext context)
    {
        var export = await _store.ExportStlAsync(request.ShapeId, request.Path, context.CancellationToken);
        return export.ToProto();
    }

    public override async Task<ExportReply> ExportOpenVDB(ExportRequest request, ServerCallContext context)
    {
        var export = await _store.ExportOpenVdbAsync(request.ShapeId, request.Path, context.CancellationToken);
        return export.ToProto();
    }

    public override async Task<PropertiesReply> GetProperties(ShapeIdRequest request, ServerCallContext context)
    {
        var properties = await _store.GetPropertiesAsync(request.ShapeId, context.CancellationToken);
        return properties.ToProto();
    }

    public override async Task<RayCastReply> RayCast(RayCastRequest request, ServerCallContext context)
    {
        var rayCast = await _store.RayCastAsync(
            request.ShapeId,
            request.Origin.ToNumerics(),
            request.Direction.ToNumerics(),
            context.CancellationToken);
        return rayCast.ToProto();
    }

    public override Task<ExecuteCommandSequenceReply> ExecuteCommandSequence(ExecuteCommandSequenceRequest request, ServerCallContext context)
    {
        return _dispatcher.ExecuteAsync(request.Commands, context.CancellationToken);
    }

    public static void MapMeshEndpoints(WebApplication app)
    {
        app.MapGet("/api/mesh/{shapeId}", async (string shapeId, GeometryStore store, CancellationToken cancellationToken) =>
        {
            var snapshot = await store.GetShapeSnapshotAsync(shapeId, cancellationToken);
            if (snapshot is null)
            {
                return Results.NotFound(new { shapeId, error = "Unknown shape id." });
            }

            return Results.Json(new
            {
                shapeId = snapshot.ShapeId,
                label = snapshot.Label,
                vertices = snapshot.Mesh.Vertices,
                faces = snapshot.Mesh.Faces,
                volumeCubicMm = snapshot.Properties.VolumeCubicMm,
            });
        });

        app.Map("/ws/mesh/{shapeId}", async (HttpContext httpContext, string shapeId, GeometryStore store, CancellationToken cancellationToken) =>
        {
            if (!httpContext.WebSockets.IsWebSocketRequest)
            {
                httpContext.Response.StatusCode = StatusCodes.Status400BadRequest;
                return;
            }

            var snapshot = await store.GetShapeSnapshotAsync(shapeId, cancellationToken);
            if (snapshot is null)
            {
                httpContext.Response.StatusCode = StatusCodes.Status404NotFound;
                return;
            }

            using var socket = await httpContext.WebSockets.AcceptWebSocketAsync();
            var payload = JsonSerializer.Serialize(new
            {
                shapeId = snapshot.ShapeId,
                label = snapshot.Label,
                vertices = snapshot.Mesh.Vertices,
                faces = snapshot.Mesh.Faces,
            });
            var bytes = Encoding.UTF8.GetBytes(payload);
            await socket.SendAsync(bytes, System.Net.WebSockets.WebSocketMessageType.Text, true, cancellationToken);
            await socket.CloseAsync(System.Net.WebSockets.WebSocketCloseStatus.NormalClosure, "mesh-sent", cancellationToken);
        });
    }
}
