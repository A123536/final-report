using System;
using System.IO;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Web.Script.Serialization;
using SolidWorks.Interop.sldworks;
using SolidWorks.Interop.swconst;

// Temporary kernel bodies only. No documents are opened, changed or saved.
// Operations2 and GetMassProperties signatures checked against SW2026 TLB/local help.
internal static class ProbeCandidateClearances
{
    static SldWorks sw;
    static Modeler modeler;
    static Body2 Cylinder(double x,double z,double y,double r,double length)
    {
        Body2 b=(Body2)modeler.CreateBodyFromCyl(new double[]{x/1000,(y-length/2)/1000,z/1000,0,1,0,r/1000,length/1000});
        if(b==null)throw new Exception("Cylinder creation failed"); return b;
    }
    static Body2 Ring(double y,double ro,double ri,double length,double x,double z)
    {
        Body2 a=Cylinder(x,z,y,ro,length),b=Cylinder(x,z,y,ri,length+2);int e;
        object[] v=a.Operations2((int)swBodyOperationType_e.SWBODYCUT,b,out e) as object[];
        if(e!=0 || v==null || v.Length!=1)throw new Exception("Ring cut failed "+e);
        return (Body2)v[0];
    }
    static Body2 Camera(double x,double z,double ux,double uz,double nx,double nz)
    {
        Body2 b=(Body2)modeler.CreateBodyFromBox3(new double[]{0,0,-.016,0,0,1,.050,.048,.032});
        if(b==null)throw new Exception("Box creation failed");
        double[] a={ux,0,uz,0,1,0,nx,0,nz,x/1000,0,z/1000,1,0,0,0};
        MathTransform t=(MathTransform)((MathUtility)sw.GetMathUtility()).CreateTransform(a);
        if(!b.ApplyTransform(t))throw new Exception("Box transform failed");return b;
    }
    static object Probe(string name,Body2 a,Body2 b,bool expectedOverlap)
    {
        int e; object[] v=a.Operations2((int)swBodyOperationType_e.SWBODYINTERSECT,b,out e) as object[];
        double volume=0;
        if(v!=null)foreach(object item in v)
        {
            double[] props=((Body2)item).GetMassProperties(1) as double[];
            if(props==null || props.Length<4)throw new Exception("No temporary-body volume");
            volume+=props[3]*1e9;
        }
        bool matched=(volume>1e-5)==expectedOverlap;
        var r=new Dictionary<string,object>();r["pair"]=name;r["kernel_error_code"]=e;
        r["result_body_count"]=v==null?0:v.Length;r["intersection_mm3"]=volume;
        r["expected_overlap"]=expectedOverlap;r["matches_analytic_prediction"]=matched;
        Console.WriteLine(name+": volume="+volume.ToString("F6")+" mm3; code="+e+"; prediction="+matched);
        if(!matched)throw new Exception("Kernel prediction mismatch: "+name);
        return r;
    }
    [STAThread]static int Main(string[] args)
    {
        try
        {
            sw=(SldWorks)Marshal.GetActiveObject("SldWorks.Application.34");
            modeler=(Modeler)sw.GetModeler();var rows=new List<object>();
            rows.Add(Probe("proposed_gear_vs_hub",Ring(18,21,4,7,0,0),Ring(0,9,4,36,0,0),true));
            rows.Add(Probe("proposed_gear_vs_bearing",Ring(18,21,4,7,0,0),Ring(23,11,4,7,0,0),true));
            rows.Add(Probe("refined_gear_vs_hub",Ring(22,21,4,7,0,0),Ring(0,9,4,32,0,0),false));
            rows.Add(Probe("refined_gear_vs_bearing",Ring(22,21,4,7,0,0),Ring(29.5,11,4,7,0,0),false));
            double offset=Math.Sqrt(75*75-14*14)-30;
            double halfbase=Math.Sqrt(165*165-4*offset*offset),uz=2*offset/165,ux=-halfbase/165;
            double nx=uz,nz=halfbase/165,sx=halfbase+45*nx,sz=-offset+45*nz;
            rows.Add(Probe("candidate_gearbox_vs_wheel",Cylinder(halfbase+51.8*nx,-offset+51.8*nz,-4,18.5,24),
                Cylinder(halfbase,-offset,0,30,28),false));
            rows.Add(Probe("proposed_camera_vs_motor_gear",Ring(-18,26,3,7,sx,sz),Camera(175,0,1,0,0,1),true));
            rows.Add(Probe("relocated_camera_vs_motor_gear",Ring(-22,26,3,7,sx,sz),
                Camera(halfbase-55*ux+55*nx,-offset-55*uz+55*nz,ux,uz,nx,nz),false));
            var payload=new Dictionary<string,object>();payload["solidworks_revision"]=sw.RevisionNumber();
            payload["scope"]="temporary primitive/ring kernel bodies, not full native assembly or real teeth";
            payload["native_documents_modified"]=false;payload["results"]=rows;
            File.WriteAllText(Path.GetFullPath(args[0]),new JavaScriptSerializer().Serialize(payload));return 0;
        }
        catch(Exception ex){Console.Error.WriteLine(ex);return 1;}
    }
}
