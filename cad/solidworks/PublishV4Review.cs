using System;
using System.IO;
using System.Linq;
using SolidWorks.Interop.sldworks;

namespace VPipeRobotSolidWorks
{
    internal static class PublishV4Review
    {
        private static void Export(ModelDoc2 model,string output)
        {
            int error=0,warning=0;
            if(!model.ForceRebuild3(false) || !model.Extension.SaveAs(output,0,1,null,ref error,ref warning)
                || error!=0 || !File.Exists(output) || new FileInfo(output).Length<1000)
                throw new InvalidOperationException("Export "+output+" error "+error);
            Console.WriteLine("STEP "+Path.GetFileName(output));
        }
        [STAThread]
        public static int Main(string[] args)
        {
            try
            {
                var app=(SldWorks)Activator.CreateInstance(Type.GetTypeFromProgID("SldWorks.Application.34"));
                string folder=Path.GetFullPath(args[0]);
                string output=Path.Combine(folder,"part_step");
                Directory.CreateDirectory(output);
                foreach(string part in Directory.GetFiles(Path.Combine(folder,"parts"),"V4*.SLDPRT"))
                {
                    int error=0,warning=0;
                    ModelDoc2 model=app.OpenDoc6(part,1,3,"",ref error,ref warning);
                    if(model==null || error!=0)throw new InvalidOperationException("Part open "+part);
                    try {Export(model,Path.Combine(output,Path.GetFileNameWithoutExtension(part)+".step"));}
                    finally {app.CloseDoc(model.GetTitle());}
                }
                int e=0,w=0;
                ModelDoc2 assembly=app.OpenDoc6(Path.Combine(folder,"V4_Robot_ID150.SLDASM"),2,3,"",ref e,ref w);
                if(assembly==null || e!=0)throw new InvalidOperationException("Assembly open");
                try
                {
                    foreach(Component2 c in (object[])((AssemblyDoc)assembly).GetComponents(false))
                        if(Path.GetFileName(c.GetPathName()).StartsWith("TestPipe"))
                        {
                            c.SetSuppression2(0);
                            if(c.GetSuppression()!=0)throw new InvalidOperationException("Pipe suppression");
                        }
                    Export(assembly,Path.Combine(folder,"V4_Robot_ID150.step"));
                }
                finally {app.CloseDoc(assembly.GetTitle());}
                return 0;
            }
            catch(Exception ex){Console.Error.WriteLine(ex);return 1;}
        }
    }
}
