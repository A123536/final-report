using System;
using System.IO;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Web.Script.Serialization;
using SolidWorks.Interop.sldworks;
using SolidWorks.Interop.swconst;

// Preserve imported BaseBody features and append native MoveFace features.
// This is an isolated dimensional draft, not a completed manufacturing assembly.
internal static class ReviseV2LocalDimensions
{
    static SldWorks sw;
    static string[] names={
        "Gear25T_m1_Envelope_D27_ID6_W7", "LinkRail_122x7x16", "WheelHub_D18_L36",
        "CenterAxle_D10_L92", "BearingEnvelope_22x8x7", "EquipmentBay_92x64x30",
        "TorsionSpringEnvelope_OD38_ID12_W6p4"};
    static string[] targets={
        "MotorGear49T_m1_Envelope_D51_ID6_W7", "LinkRail_V2_131x7x16",
        "WheelHub_V2_D18_L32_BORE_PENDING", "CenterAxle_V2_D8_L104",
        "Bearing619_8_Envelope_19x8x6", "EquipmentBay_V2_90x62x30_SHELL_PENDING",
        "TorsionSpring_V2_FREE_Envelope_OD32_ID26_W25p198_LEGS_PENDING"};
    static double[][] expected={new double[]{51,51,7},new double[]{131,7,16},
        new double[]{18,18,32},new double[]{8,8,104},new double[]{19,19,6},
        new double[]{90,62,30},new double[]{32,32,25.198275862068957}};
    static Body2 Body(ModelDoc2 m)
    {
        object[] bodies=((PartDoc)m).GetBodies2(0,false) as object[];
        if(bodies==null || bodies.Length!=1)throw new Exception("Expected one solid body");
        return (Body2)bodies[0];
    }
    static double[] Extent(ModelDoc2 m)
    {
        double[] b=Body(m).GetBodyBox() as double[];
        return new double[]{1000*(b[3]-b[0]),1000*(b[4]-b[1]),1000*(b[5]-b[2])};
    }
    static void Offset(ModelDoc2 m,bool cylinder,int axis,double oldRadius,double delta,string label)
    {
        m.ClearSelection2(true);
        object[] faces=Body(m).GetFaces() as object[];int count=0;
        SelectData sd=((SelectionMgr)m.SelectionManager).CreateSelectData();sd.Mark=1;
        foreach(object raw in faces)
        {
            Face2 f=(Face2)raw;Surface surf=(Surface)f.GetSurface();bool match=false;
            if(cylinder && surf.IsCylinder())
            {
                double[] p=surf.CylinderParams as double[];
                match=p!=null && Math.Abs(p[6]*1000-oldRadius)<1e-5;
            }
            if(!cylinder && surf.IsPlane())
            {
                double[] p=surf.PlaneParams as double[];
                match=p!=null && Math.Abs(Math.Abs(p[axis])-1)<1e-6;
            }
            if(match)
            {
                if(!((Entity)f).Select4(count>0,sd))throw new Exception("Face selection failed");count++;
            }
        }
        if(count!=(cylinder?1:2))throw new Exception(label+": unexpected face count "+count);
        Feature feat=m.FeatureManager.InsertMoveFace3((int)swMoveFaceType_e.swMoveFaceTypeOffset,
            delta<0,0,Math.Abs(delta)/1000,null,null,(int)swEndConditions_e.swEndCondBlind,0);
        if(feat==null)throw new Exception("MoveFace failed: "+label);
        feat.Name=label;m.ClearSelection2(true);
        if(!m.ForceRebuild3(false))throw new Exception("Rebuild error: "+label);
    }
    static ModelDoc2 Open(string path,bool readOnly)
    {
        int e=0,w=0;ModelDoc2 m=sw.OpenDoc6(path,1,readOnly?3:1,"",ref e,ref w);
        if(m==null || e!=0)throw new Exception("Open failed "+path+" errors="+e);
        return m;
    }
    static void Verify(ModelDoc2 m,double[] target)
    {
        double[] actual=Extent(m);
        for(int j=0;j<3;j++)if(Math.Abs(actual[j]-target[j])>.001)
            throw new Exception("Dimension mismatch "+string.Join(",",actual)+" target "+string.Join(",",target));
    }
    [STAThread]static int Main(string[] args)
    {
        try
        {
            if(args[0]=="--audit-folder")
            {
                sw=(SldWorks)Marshal.GetActiveObject("SldWorks.Application.34");
                var audit=new List<object>();
                foreach(string path in Directory.GetFiles(Path.GetFullPath(args[1]),"*.SLDPRT"))
                {
                    ModelDoc2 m=Open(path,true);var row=new Dictionary<string,object>();
                    row["file"]=Path.GetFileName(path);row["dimensions_mm"]=Extent(m);
                    var radii=new SortedSet<double>();object[] faces=Body(m).GetFaces() as object[];
                    foreach(object raw in faces){Surface s=(Surface)((Face2)raw).GetSurface();
                        if(s.IsCylinder()){double[] p=s.CylinderParams as double[];radii.Add(Math.Round(p[6]*1000,6));}}
                    row["cylindrical_radii_mm"]=new List<double>(radii);
                    double[] mass=Body(m).GetMassProperties(1) as double[];row["volume_mm3"]=mass[3]*1e9;
                    audit.Add(row);sw.CloseDoc(m.GetTitle());
                }
                File.WriteAllText(Path.GetFullPath(args[2]),new JavaScriptSerializer().Serialize(audit));return 0;
            }
            string source=Path.GetFullPath(args[0]),dest=Path.GetFullPath(args[1]);
            string stage=Path.GetFullPath(args[2]);Directory.CreateDirectory(dest);Directory.CreateDirectory(stage);
            bool v3=args.Length>3 && args[3]=="--v3";
            if(v3)
            {
                var ns=new List<string>(names);ns.Add("Gear40T_m1_Envelope_D42_ID8_W7");names=ns.ToArray();
                var ts=new List<string>(targets);ts.Add("WheelGear45T_m1_Envelope_D47_ID8_W7");targets=ts.ToArray();
                for(int j=0;j<targets.Length;j++)targets[j]=targets[j].Replace("_V2_","_V3_");
                targets[0]="MotorGear45T_m1_Envelope_D47_ID6_W7";
                targets[6]="TorsionSpring_V3_FREE_Envelope_OD32_ID26_W23p180_LEGS_PENDING";
                var es=new List<double[]>(expected);es.Add(new double[]{47,47,7});expected=es.ToArray();
                expected[0]=new double[]{47,47,7};expected[6]=new double[]{32,32,23.18025078369906};
            }
            sw=(SldWorks)Marshal.GetActiveObject("SldWorks.Application.34");var results=new List<object>();
            int limit=args.Length>3 && !v3?int.Parse(args[3]):names.Length;
            for(int i=0;i<limit;i++)
            {
                string final=Path.Combine(dest,targets[i]+".SLDPRT");
                if(File.Exists(final))throw new Exception("Refusing to overwrite "+final);
                string staged=Path.Combine(stage,targets[i]+".SLDPRT");File.Copy(Path.Combine(source,names[i]+".SLDPRT"),staged);
                ModelDoc2 m=Open(staged,false);double[] before=Extent(m);
                if(i==0)Offset(m,true,0,13.5,(expected[i][0]-27)/2,v3?"V3_Pinion45_Outer_D47":"V2_Pinion49_Outer_D51");
                if(i==1)Offset(m,false,0,0,4.5,"V2_Rail_Length131");
                if(i==2)Offset(m,false,2,0,-2,"V2_Hub_Length32");
                if(i==3){Offset(m,true,0,5,-1,"V2_CenterAxle_D8");Offset(m,false,2,0,6,"V2_CenterAxle_Length104");}
                if(i==4){Offset(m,true,0,11,-1.5,"V2_Bearing_OD19");Offset(m,false,2,0,-.5,"V2_Bearing_Width6");}
                if(i==5){Offset(m,false,0,0,-1,"V2_Bay_Length90");Offset(m,false,1,0,-1,"V2_Bay_Width62");}
                if(i==6){Offset(m,true,0,19,-3,"V2_Spring_Free_OD32");Offset(m,true,0,6,-7,"V2_Spring_Free_ID26");
                    Offset(m,false,2,0,(expected[i][2]-6.4)/2,"V2_Spring_Free_BodyLength");}
                if(i==7)Offset(m,true,0,21,2.5,"V3_WheelGear45_Outer_D47");
                Verify(m,expected[i]);
                int save=m.SaveAs3(final,0,(int)swSaveAsOptions_e.swSaveAsOptions_Silent);
                if(save!=0)throw new Exception("Save failed "+save);
                sw.CloseDoc(m.GetTitle());
                ModelDoc2 reopened=Open(final,true);Verify(reopened,expected[i]);
                var row=new Dictionary<string,object>();row["source"]=names[i]+".SLDPRT";
                row["output"]=final;row["before_mm"]=before;row["after_mm"]=Extent(reopened);
                var features=new List<object>();Feature f=reopened.FirstFeature() as Feature;
                while(f!=null){if(f.GetTypeName2()=="BaseBody" || f.Name.StartsWith("V2_") || f.Name.StartsWith("V3_"))
                    features.Add(new string[]{f.Name,f.GetTypeName2()});f=f.GetNextFeature() as Feature;}
                row["retained_and_appended_features"]=features;
                row["reopened_dimension_check"]=true;results.Add(row);
                reopened.ShowNamedView2("",(int)swStandardViews_e.swIsometricView);reopened.ViewZoomtofit2();
                string bmp=Path.Combine(stage,targets[i]+".bmp");
                if(!reopened.SaveBMP(bmp,1100,800))throw new Exception("Preview failed");
                sw.CloseDoc(reopened.GetTitle());Console.WriteLine("VERIFIED_LOCAL_PART="+targets[i]);
            }
            var data=new Dictionary<string,object>();data["status"]="dimensional_draft_not_manufacturing_release";
            data["source_models_modified"]=false;data["results"]=results;
            File.WriteAllText(Path.Combine(dest,"native_part_edits.json"),new JavaScriptSerializer().Serialize(data));return 0;
        }
        catch(Exception e){Console.Error.WriteLine(e);return 1;}
    }
}
