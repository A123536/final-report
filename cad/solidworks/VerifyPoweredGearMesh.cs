using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Web.Script.Serialization;
using SolidWorks.Interop.sldworks;
using SolidWorks.Interop.swconst;

// Read-only test. Rotate temporary copies of the two real gear bodies in their shared frame.
internal static class VerifyPoweredGearMesh
{
    private const string Motor = "R02_45T_Motor_Gear_D6_M3_Retention";
    private const string Wheel = "Gear45_Wheel_D8D_Centered";
    private const double OverlapToleranceMm3 = 1e-5;
    private const double PitchDegrees = 360.0 / 45.0;

    private static string Key(Component2 component)
    {
        return Path.GetFileNameWithoutExtension(component.GetPathName());
    }

    private static double[] TransformOf(Component2 component)
    {
        return (double[])component.Transform2.ArrayData;
    }

    private static double Dot(double[] a, int i, double[] b, int j)
    {
        return a[i]*b[j] + a[i+1]*b[j+1] + a[i+2]*b[j+2];
    }

    private static void Near(double value, double target, string label)
    {
        if (Math.Abs(value-target) > .000005)
            throw new InvalidOperationException(label + ": expected " + target + ", measured " + value);
    }

    private static object CheckMount(Component2 motor, Component2 wheel)
    {
        var a = TransformOf(motor);
        var b = TransformOf(wheel);
        var offset = new[] {1000*(a[9]-b[9]),1000*(a[10]-b[10]),1000*(a[11]-b[11])};
        for (int i=0; i<9; i++)
            Near(a[i],b[i],"Both gears must have the same orientation in " + motor.Name2);
        Near(Dot(offset,0,b,0),45,"Centre distance along local X");
        Near(Dot(offset,0,b,3),0,"Side offset");
        Near(Dot(offset,0,b,6),0,"Axial offset of the gear centres");
        Near(a[12],1,"Motor scale");
        Near(b[12],1,"Wheel scale");
        return new {
            side = a[9] > 0 ? "front" : "rear",
            motor = motor.Name2, wheel = wheel.Name2,
            center_distance_mm = Dot(offset,0,b,0),
            axial_offset_mm = Dot(offset,0,b,6),
            parallel_local_frames = true
        };
    }

    private static Body2 ReadSolid(Component2 component)
    {
        var part = component.GetModelDoc2() as PartDoc;
        var bodies = part == null ? null : part.GetBodies2(0,false) as object[];
        if (bodies == null || bodies.Length != 1)
            throw new InvalidOperationException("Expected one resolved solid: " + component.Name2);
        return (Body2)bodies[0];
    }

    private static Body2 At(MathUtility math, Body2 source, double xMm, double degrees)
    {
        double phase = degrees * Math.PI / 180;
        double c = Math.Cos(phase), s = Math.Sin(phase);
        var t = (MathTransform)math.CreateTransform(new[] {
            c,s,0, -s,c,0, 0,0,1, xMm/1000,0,0, 1,0,0,0 });
        var body = (Body2)source.Copy();
        if (t == null || !body.ApplyTransform(t)) throw new InvalidOperationException("Gear body rotation failed");
        return body;
    }

    private sealed class Sample
    {
        public double center_distance_mm, motor_deg, wheel_deg, positive_overlap_mm3;
        public int kernel_code;
    }

    private static Sample SamplePair(MathUtility math, Body2 motor, Body2 wheel, double distance, double phase)
    {
        var first = At(math,motor,distance,phase);
        var second = At(math,wheel,0,-phase);
        int code;
        var results = first.Operations2((int)swBodyOperationType_e.SWBODYINTERSECT,second,out code) as object[];
        if (!new[] {0,5,6,1067}.Contains(code))
            throw new InvalidOperationException("Unresolved kernel result at " + distance + " mm / " + phase + " degrees: " + code);
        double total = 0;
        foreach (Body2 piece in results ?? new object[0])
        {
            var properties = piece.GetMassProperties(1) as double[];
            if (properties == null || properties.Length < 4) throw new InvalidOperationException("Read intersection volume");
            total += properties[3] * 1e9;
        }
        return new Sample {center_distance_mm=distance,motor_deg=phase,wheel_deg=-phase,positive_overlap_mm3=total,kernel_code=code};
    }

    private static string FileHash(string path)
    {
        using (var stream = File.OpenRead(path))
        using (var sha = SHA256.Create())
            return BitConverter.ToString(sha.ComputeHash(stream)).Replace("-","").ToLowerInvariant();
    }

    [STAThread]
    internal static int Main(string[] args)
    {
        if (args.Length != 2)
        {
            Console.Error.WriteLine("Usage: VerifyPoweredGearMesh <R02_Powered_ID150.SLDASM> <report.json>");
            return 2;
        }
        SldWorks sw = null;
        ModelDoc2 doc = null;
        try
        {
            string path = Path.GetFullPath(args[0]);
            string partRoot = Path.Combine(Path.GetDirectoryName(path),"parts") + Path.DirectorySeparatorChar;
            string assemblyHash = FileHash(path);
            var gearHashes = new[] {Motor,Wheel}.ToDictionary(k=>k,k=>FileHash(Path.Combine(partRoot,k+".SLDPRT")));
            try { sw = (SldWorks)Marshal.GetActiveObject("SldWorks.Application.34"); }
            catch (COMException) { sw = (SldWorks)Activator.CreateInstance(Type.GetTypeFromProgID("SldWorks.Application.34")); }
            if (sw.GetOpenDocumentByName(path) != null)
                throw new InvalidOperationException("Run on a closed verification copy of the assembly.");
            int error=0,warning=0;
            doc = sw.OpenDoc6(path,2,3,"",ref error,ref warning) as ModelDoc2;
            if (doc == null || error != 0 || !String.Equals(doc.GetPathName(),path,StringComparison.OrdinalIgnoreCase))
                throw new InvalidOperationException("Open read-only assembly " + error);
            var assembly = (AssemblyDoc)doc;
            assembly.ResolveAllLightWeightComponents(false);
            if (!doc.ForceRebuild3(false)) throw new InvalidOperationException("Rebuild assembly");
            var assemblies = ((object[])assembly.GetComponents(true)).Cast<Component2>().ToArray();
            var motors = assemblies.Where(c => Key(c)==Motor).OrderBy(c=>TransformOf(c)[9]).ToArray();
            var wheels = assemblies.Where(c => Key(c)==Wheel).OrderBy(c=>TransformOf(c)[9]).ToArray();
            if (motors.Length!=2 || wheels.Length!=2) throw new InvalidOperationException("Expected two powered pairs");
            foreach (var part in motors.Concat(wheels))
                if (!Path.GetFullPath(part.GetPathName()).Equals(Path.Combine(partRoot,Key(part)+".SLDPRT"),StringComparison.OrdinalIgnoreCase))
                    throw new InvalidOperationException("Non-local gear reference: " + part.GetPathName());
            var mounts = motors.Zip(wheels,CheckMount).ToArray();
            if (motors.Select(c=>c.GetPathName()).Distinct().Count()!=1 || wheels.Select(c=>c.GetPathName()).Distinct().Count()!=1)
                throw new InvalidOperationException("Cannot share one tooth sweep across different part definitions");
            var m = ReadSolid(motors[0]);
            var w = ReadSolid(wheels[0]);
            var math = (MathUtility)sw.GetMathUtility();
            Console.WriteLine("REOPENED: two equal 45 mm pairs, testing temporary gear solids");
            var positive = SamplePair(math,m,w,44,0);
            var negative = SamplePair(math,m,w,48,0);
            if (positive.positive_overlap_mm3 <= OverlapToleranceMm3 || negative.positive_overlap_mm3 > OverlapToleranceMm3)
                throw new InvalidOperationException("Intersection controls failed");
            var samples = new List<Sample>();
            foreach (double distance in new[] {45.0,44.95,44.90,45.05,45.10})
            {
                for (int index=0; index<=32; index++)
                    samples.Add(SamplePair(math,m,w,distance,index*PitchDegrees/32.0));
                var batch = samples.Where(s=>s.center_distance_mm==distance).ToArray();
                Console.WriteLine(String.Format(CultureInfo.InvariantCulture,
                    "DISTANCE {0:F2} mm: {1} samples, maximum overlap {2:F8} mm3",
                    distance,batch.Length,batch.Max(s=>s.positive_overlap_mm3)));
            }
            var nominal = samples.Where(s=>s.center_distance_mm==45).ToArray();
            var report = new {
                solidworks_revision=sw.RevisionNumber(), assembly=Path.GetFileName(path), assembly_sha256=assemblyHash,
                gear_sha256=gearHashes,
                open_warning=warning, mounting=mounts, tooth_pitch_deg=PitchDegrees, sample_step_deg=PitchDegrees/32,
                positive_overlap_threshold_mm3=OverlapToleranceMm3, positive_control=positive, negative_control=negative,
                nominal_geometric_sweep_passed=nominal.All(s=>s.positive_overlap_mm3<=OverlapToleranceMm3),
                distance_sensitivity=samples.GroupBy(s=>s.center_distance_mm).Select(g=>new {
                    center_distance_mm=g.Key, tested_count=g.Count(),
                    overlap_count=g.Count(s=>s.positive_overlap_mm3>OverlapToleranceMm3),
                    maximum_overlap_mm3=g.Max(s=>s.positive_overlap_mm3)
                }).ToArray(),
                samples=samples,
                scope="Geometric solid overlap at discrete phases and fixed offsets. No force, wear, tooth contact ratio or measured backlash."
            };
            File.WriteAllText(Path.GetFullPath(args[1]),new JavaScriptSerializer().Serialize(report));
            return 0;
        }
        catch (Exception ex) { Console.Error.WriteLine(ex); return 1; }
        finally { if (doc != null && sw != null) sw.CloseDoc(doc.GetTitle()); }
    }
}
