using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Globalization;
using System.Web.Script.Serialization;
using SolidWorks.Interop.sldworks;

namespace VPipeRobotSolidWorks
{
    internal static class VerifyV4Motion
    {
        [STAThread]
        public static int Main(string[] args)
        {
            SldWorks app=null;
            ModelDoc2 model=null;
            try
            {
                app=(SldWorks)Activator.CreateInstance(Type.GetTypeFromProgID("SldWorks.Application.34"));
                string path=Path.GetFullPath(args[0]);
                int error=0,warning=0;
                model=app.OpenDoc6(path,2,3,"",ref error,ref warning);
                if(model==null || error!=0)throw new InvalidOperationException("Reopen motion "+error);
                var assembly=(AssemblyDoc)model;
                var all=((object[])assembly.GetComponents(false)).Cast<Component2>().ToArray();
                var active=all.Where(c=>c.GetSuppression()!=0).ToArray();
                var front=active.Single(c=>new[]{"V4_Front_Opposite","V5_Front_Opposite","M5_Front_Opposite"}
                    .Any(Path.GetFileName(c.GetPathName()).StartsWith));
                var rear=active.Single(c=>Path.GetFileName(c.GetPathName()).StartsWith("V4_Rear_Drive") || Path.GetFileName(c.GetPathName()).StartsWith("V5_Rear_Drive"));
                double[] f=(double[])front.Transform2.ArrayData;
                var samples=new List<object>();
                var persistentMates=new List<object>();
                Dimension angleDimension=null;
                for(Feature group=(Feature)model.FirstFeature();group!=null;group=(Feature)group.GetNextFeature())
                    if(group.GetTypeName2()=="MateGroup")
                        for(Feature feature=(Feature)group.GetFirstSubFeature();feature!=null;feature=(Feature)feature.GetNextSubFeature())
                        {
                            var mate=feature.GetSpecificFeature2() as Mate2;
                            if(mate!=null)
                            {
                                persistentMates.Add(new{feature=feature.Name,type=mate.Type,entities=mate.GetMateEntityCount()});
                                if(mate.Type==6)angleDimension=mate.DisplayDimension2[0].GetDimension2(0);
                            }
                        }
                if(angleDimension==null)throw new InvalidOperationException("Joint angle dimension not found after reopen");
                double original=angleDimension.SystemValue;
                bool passed=true;
                int singleIndex = Array.IndexOf(args,"--at");
                bool single = singleIndex >= 0;
                double[] stations = single
                    ? new[]{double.Parse(args[singleIndex+1],CultureInfo.InvariantCulture)}
                    : Enumerable.Range(0,81).Select(index=>90+index*.5).ToArray();
                foreach(double target in stations)
                {
                    angleDimension.SystemValue=target*Math.PI/180;
                    bool solved=model.ForceRebuild3(false);
                    double[] actual=(double[])rear.Transform2.ArrayData;
                    double beta=Math.Acos(Math.Max(-1,Math.Min(1,f[0]*actual[0]+f[1]*actual[1]+f[2]*actual[2])))*180/Math.PI;
                    if(!solved || Math.Abs(beta-target)>.02)throw new InvalidOperationException("Sweep solve "+target);
                    double hingeError=Math.Sqrt(Enumerable.Range(0,3).Sum(i=>Math.Pow(
                        (f[i]-actual[i])*165+(f[i+9]-actual[i+9])*1000,2)));
                    if(hingeError>.02)
                    {
                        passed=false;
                        Console.WriteLine("HINGE_OFFSET "+target+" "+hingeError+" mm");
                    }
                    var manager=assembly.InterferenceDetectionManager;
                    var hits=new List<object>();
                    try
                    {
                        manager.TreatCoincidenceAsInterference=false;
                        manager.IgnoreHiddenBodies=false;
                        manager.ShowIgnoredInterferences=true;
                        manager.IncludeMultibodyPartInterferences=true;
                        manager.UseTransform=true;
                        foreach(Interference hit in manager.GetInterferences() as object[] ?? new object[0])
                            if(hit.Volume*1e9>1e-5)
                            {
                                var colliding=((object[])hit.Components).Cast<Component2>().ToArray();
                                string[] names=colliding.Select(c=>c.Name2).ToArray();
                                Body2 overlap=hit.GetInterferenceBody() as Body2;
                                hits.Add(new{parts=names,
                                    volume_mm3=hit.Volume*1e9, box_m=overlap==null?null:overlap.GetBodyBox(),
                                    component_transforms=colliding.Select(c=>(double[])c.Transform2.ArrayData).ToArray()});
                                Console.WriteLine(string.Join(" / ",names)+" "+hit.Volume*1e9+" mm3");
                            }
                    }
                    finally {manager.Done();}
                    if(hits.Count>0)passed=false;
                    samples.Add(new{target_deg=target,actual_deg=beta,hinge_axis_origin_error_mm=hingeError,interferences=hits});
                    if(single || target%5==0 || hits.Count>0)Console.WriteLine("SWEEP "+target+" hits "+hits.Count);
                    if(!passed && Array.IndexOf(args,"--first-failure")>=0)break;
                }
                angleDimension.SystemValue=original;
                if(!model.ForceRebuild3(false))throw new InvalidOperationException("Restore");
                model.ShowNamedView2("",7);
                model.ViewZoomtofit2();
                if(!single && !model.SaveBMP(Path.ChangeExtension(path,"bmp"),1500,900))throw new InvalidOperationException("Motion preview");
                var json=new JavaScriptSerializer{MaxJsonLength=10000000};
                string report=single?"motion_pose_"+stations[0].ToString(CultureInfo.InvariantCulture)+"_validation.json":"motion_sweep_validation.json";
                File.WriteAllText(Path.Combine(Path.GetDirectoryName(path),report),
                    json.Serialize(new{passed=passed,reopened_mates=persistentMates,fixed_count=active.Count(c=>c.IsFixed()),
                        active_count=active.Length,suppressed=all.Where(c=>c.GetSuppression()==0).Select(c=>c.Name2).ToArray(),
                        scope="Native rigid components only; pipe, deforming springs and cross-joint harness suppressed",samples=samples}));
                return passed?0:2;
            }
            catch(Exception ex){Console.Error.WriteLine(ex);return 1;}
            finally {if(model!=null && app!=null)app.CloseDoc(model.GetTitle());}
        }
    }
}
