using System;
using System.Collections.Generic;
using System.IO;
using System.Runtime.InteropServices;
using System.Web.Script.Serialization;
using SolidWorks.Interop.sldworks;

namespace VPipeRobotSolidWorks
{
    internal static class AuditV3Assembly
    {
        [STAThread]
        public static int Main(string[] args)
        {
            ModelDoc2 model=null;
            SldWorks sw=null;
            InterferenceDetectionMgr manager=null;
            try
            {
                try {sw=(SldWorks)Marshal.GetActiveObject("SldWorks.Application.34");}
                catch(COMException) {sw=(SldWorks)Activator.CreateInstance(Type.GetTypeFromProgID("SldWorks.Application.34"));}
                string path=Path.GetFullPath(args[0]);
                string folder=Path.GetDirectoryName(path);
                int e=0,w=0;
                model=sw.OpenDoc6(path,2,3,"",ref e,ref w);
                if(model==null || e!=0) throw new InvalidOperationException("Assembly reopen error "+e);
                AssemblyDoc assembly=(AssemblyDoc)model;
                if(!model.ForceRebuild3(false)) throw new InvalidOperationException("Rebuild failed");
                var components=new List<object>();
                var hits=new List<object>();
                var volumes=new Dictionary<string,double>();
                var centroids=new Dictionary<string,double[]>();
                var localBoxes=new Dictionary<string,double[]>();
                Component2 pipe=null;
                foreach(object item in (object[])assembly.GetComponents(false))
                {
                    var c=(Component2)item;
                    if(Array.IndexOf(args,"--skip-suppressed")>=0 && c.GetSuppression()==0)continue;
                    string refpath=c.GetPathName();
                    if(!Path.GetFullPath(refpath).StartsWith(Path.Combine(folder,"parts")+Path.DirectorySeparatorChar,
                        StringComparison.OrdinalIgnoreCase))
                        throw new InvalidOperationException("Unexpected external reference "+refpath);
                    if(Path.GetFileName(refpath).StartsWith("TestPipe_ID")) pipe=c;
                    if(!volumes.ContainsKey(refpath))
                    {
                        ModelDoc2 part=(ModelDoc2)c.GetModelDoc2();
                        if(part==null) throw new InvalidOperationException("Unresolved part "+c.Name2);
                        double volume=0;
                        var firstMoment=new double[3];
                        var limits=new[]{double.PositiveInfinity,double.PositiveInfinity,double.PositiveInfinity,
                                         double.NegativeInfinity,double.NegativeInfinity,double.NegativeInfinity};
                        object[] bodies=((PartDoc)part).GetBodies2(0,false) as object[];
                        if(bodies==null || bodies.Length==0)throw new InvalidOperationException("No solid "+c.Name2);
                        foreach(object b in bodies)
                        {
                            var properties=(double[])((Body2)b).GetMassProperties(1);
                            var bounds=(double[])((Body2)b).GetBodyBox();
                            volume+=properties[3]*1e9;
                            for(int j=0;j<3;j++)
                            {
                                firstMoment[j]+=properties[j]*properties[3]*1e9;
                                limits[j]=Math.Min(limits[j],bounds[j]);
                                limits[j+3]=Math.Max(limits[j+3],bounds[j+3]);
                            }
                        }
                        if(volume<=0)throw new InvalidOperationException("Nonpositive solid volume "+c.Name2);
                        volumes.Add(refpath,volume);
                        for(int j=0;j<3;j++)firstMoment[j]/=volume;
                        centroids.Add(refpath,firstMoment);
                        localBoxes.Add(refpath,limits);
                    }
                    components.Add(new { name=c.Name2,file=Path.GetFileName(refpath),
                        transform=(double[])c.Transform2.ArrayData,volume_mm3=volumes[refpath],
                        local_centroid_m=centroids[refpath],
                        local_box_m=localBoxes[refpath],
                        box_m=c.GetBox(false,false),fixed_component=c.IsFixed() });
                }
                if(pipe==null && Array.IndexOf(args,"--no-pipe")<0)
                    throw new InvalidOperationException("Test pipe missing");
                manager=assembly.InterferenceDetectionManager;
                manager.TreatCoincidenceAsInterference=false;
                manager.IgnoreHiddenBodies=false;
                manager.ShowIgnoredInterferences=true;
                manager.IncludeMultibodyPartInterferences=true;
                manager.MakeInterferingPartsTransparent=false;
                manager.UseTransform=true;
                foreach(object item in (manager.GetInterferences() as object[] ?? new object[0]))
                {
                    var i=(Interference)item;
                    var names=new List<string>();
                    foreach(object c in (object[])i.Components) names.Add(((Component2)c).Name2);
                    Body2 hitBody=i.GetInterferenceBody() as Body2;
                    hits.Add(new { names=names,volume_mm3=i.Volume*1e9,
                        box_m=hitBody==null?null:hitBody.GetBodyBox() });
                    Console.WriteLine(string.Join(" / ",names)+" = "+(i.Volume*1e9).ToString("F8")+" mm3");
                }
                manager.Done();manager=null;
                string prefix=Path.Combine(folder,Path.GetFileNameWithoutExtension(path));
                var json=new JavaScriptSerializer { MaxJsonLength=10000000 };
                File.WriteAllText(prefix+"_audit.json",json.Serialize(new {assembly=Path.GetFileName(path),
                    open_warning=w,rebuild_passed=true,component_count=components.Count,components=components,interferences=hits}));
                Console.WriteLine("COMPONENTS="+components.Count+" INTERFERENCES="+hits.Count);
                if(Array.IndexOf(args,"--views")>=0)
                {
                    if(pipe!=null)pipe.Visible=0;
                    model.ClearSelection2(true);
                    foreach (int view in new[]{7,1,5,4})
                    {
                        model.ShowNamedView2("",view);
                        model.ViewZoomtofit2();
                        if(!model.SaveBMP(prefix+"_view"+view+".bmp",1500,900))
                            throw new InvalidOperationException("View export failed "+view);
                    }
                }
                if(args.Length>1 && args[1]=="--joint-views")
                {
                    pipe.Visible=0;
                    model.ClearSelection2(true);
                    model.ShowNamedView2("",7);
                    model.ViewZoomtofit2();
                    if(!model.SaveBMP(prefix+"_overview.bmp",1500,900))
                        throw new InvalidOperationException("Sensor overview failed");
                    bool selected=false;
                    foreach(object item in (object[])assembly.GetComponents(false))
                    {
                        var c=(Component2)item;
                        string n=Path.GetFileName(c.GetPathName());
                        if(n.StartsWith("JointSensor_Front") || n.StartsWith("JointSensor_Rear") ||
                           n.StartsWith("JointSensor_Custom") || n.StartsWith("JointSensor_Diametric"))
                        {
                            if(!c.Select4(selected,null,false))throw new InvalidOperationException("Preview select "+n);
                            selected=true;
                        }
                    }
                    if(!selected)throw new InvalidOperationException("Sensor parts missing");
                    model.ViewZoomToSelection();
                    model.ClearSelection2(true);
                    if(!model.SaveBMP(prefix+"_joint.bmp",1500,900))
                        throw new InvalidOperationException("Sensor detail failed");
                }
                return 0;
            }
            catch(Exception e){Console.Error.WriteLine(e);return 1;}
            finally
            {
                if(manager!=null)manager.Done();
                if(model!=null && sw!=null)sw.CloseDoc(model.GetTitle());
            }
        }
    }
}
