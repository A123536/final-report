using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Runtime.InteropServices;
using SolidWorks.Interop.sldworks;
using SolidWorks.Interop.swconst;

namespace VPipeRobotSolidWorks
{
    internal sealed partial class Generator
    {
        private static readonly double[] Aluminum = Appearance(.68,.73,.80,0);
        private static readonly double[] Black = Appearance(.12,.15,.17,0);
        private static readonly double[] Blue = Appearance(.15,.47,.73,0);
        private static readonly double[] Gold = Appearance(.88,.53,.16,0);
        private static readonly double[] Purple = Appearance(.64,.31,.71,0);
        private static readonly double[] Green = Appearance(.15,.58,.36,0);

        private Body2 Join(Body2 a, Body2 b, string label)
        { return BooleanBody(a,b,swBodyOperationType_e.SWBODYADD,label); }
        private Body2 Cut(Body2 a, Body2 b, string label)
        { return BooleanBody(a,b,swBodyOperationType_e.SWBODYCUT,label); }
        private Body2 Ring(V3 c, V3 axis, double od, double id, double length)
        { return Cut(CylinderBody(c,axis,od,length),CylinderBody(c,axis,id,length+2),"ring bore"); }
        private Body2 Box(double x0,double x1,double y0,double y1,double z0,double z1)
        { return BoxBody((x0+x1)/2,(y0+y1)/2,(z0+z1)/2,x1-x0,y1-y0,z1-z0); }
        private Body2 DProfile(double diameter,double flat,double length)
        {
            return Cut(CylinderBody(new V3(),Ez,diameter,length),
                Box(flat,diameter,-diameter,diameter,-length,length),"D profile");
        }

        private void Register(string key, string source = null)
        {
            string path=PartPath(key);
            if (!File.Exists(path) && source!=null) File.Copy(source,path);
            if (!File.Exists(path)) throw new FileNotFoundException(key,path);
            _partFiles[key]=path;
        }

        private void Wheel(string key, double bore, double flat)
        {
            Body2 wheel=Ring(new V3(),Ez,60,52,28);
            wheel=Join(wheel,BoxBody(0,0,0,54,8,10),"spoke 1");
            wheel=Join(wheel,BoxBody(0,0,0,8,54,10),"spoke 2");
            wheel=Join(wheel,CylinderBody(new V3(),Ez,32,28),"wheel center");
            wheel=Cut(wheel,DProfile(bore,flat,32),"wheel center bore");
            SaveBodyPart(key,wheel,Black);
        }

        private void V3Motor()
        {
            // Shaft-relative coordinates: X eccentric direction and Z output direction.
            Body2 housing=CylinderBody(new V3(6.8,0,-12),Ez,37,24);
            housing=Join(housing,CylinderBody(new V3(0,0,2.9),Ez,11.95,6.2),"pilot boss");
            housing=Cut(housing,CylinderBody(new V3(0,0,4),Ez,6.18,8.1),"pilot shaft clearance");
            for (int i=0;i<6;i++)
            {
                double angle=i*Math.PI/3;
                V3 c=new V3(6.8+15.5*Math.Cos(angle),15.5*Math.Sin(angle),-1.45);
                housing=Cut(housing,CylinderBody(c,Ez,3.05,3.2),"motor attachment interface");
            }
            SaveBodyPart("JGB37_Gearbox_Eccentric6p8",housing,Aluminum);
            Body2 shaft=CylinderBody(new V3(0,0,13.55),Ez,6,15.3);
            shaft=Cut(shaft,Box(2.5,4,-4,4,9.2,22),"D flat");
            SaveBodyPart("Motor_Output_D6_Flat",shaft,Aluminum);
        }

        private void Rail(string key,bool driveSide,double pivotY,bool rearArm)
        {
            // Local X is toward the hinge, Y is lateral and Z is inward from the wheel.
            Body2 rail=Box(14,145,31.5,38.5,-8,8);
            double bearingY=driveSide?29.5:23;
            rail=Join(rail,Box(4,19,bearingY-2.9,38.5,-7,7),"axle bearing bridge");
            rail=Join(rail,CylinderBody(new V3(0,(bearingY-3+38.5)/2,0),Ey,25,38.5-bearingY+3),"axle bearing seat");
            rail=Cut(rail,CylinderBody(new V3(0,(bearingY+38.5)/2,0),Ey,19.08,38.5-bearingY+8),"axle seat bore");
            rail=Join(rail,Box(136,143,34,pivotY+1.3,-5,5),"hinge offset");
            rail=Join(rail,Box(138,165,pivotY-1.4,pivotY+1.4,-5,5),"hinge tongue");
            rail=Join(rail,CylinderBody(new V3(165,pivotY,0),Ey,20,2.8),"hinge eye");
            rail=Cut(rail,CylinderBody(new V3(165,pivotY,0),Ey,8.12,4.8),"hinge bore");
            double anchorY=rearArm?37.9:15.95;
            rail=Join(rail,Box(142,148.5,rearArm?33:14.25,rearArm?40:35,-3,3),"spring anchor");
            double phi=(2520-360*(6.72675026123302+20.0/360))*Math.PI/360;
            rail=Cut(rail,CylinderBody(new V3(147.3,anchorY,0),
                new V3(-Math.Sin(phi),rearArm?.036:-.036,Math.Cos(phi)*(driveSide?1:-1)),4.2,13),"spring wire seat");
            rail=Join(rail,Box(76,88,31,34,-2,3),"bay mounting ledge");
            // Drill enclosure mounting points in the outer side of the integral ledge.
            rail=Cut(rail,CylinderBody(new V3(82,34,0),Ey,3.2,10),"bay mounting hole");
            if (driveSide)
            {
                rail=Join(rail,Box(26,32,33,38.5,4,58),"motor upright");
                rail=Join(rail,Box(26,32,8,38.5,49,56),"motor transverse bridge");
                rail=Join(rail,Box(12,30,8,11,48,56),"motor mounting ear");
                // Shaft is at Z45, body center at Z51.8.
                rail=Join(rail,CylinderBody(new V3(0,9.5,51.8),Ey,36,3),"motor flange plate");
                rail=Cut(rail,CylinderBody(new V3(0,9.5,45),Ey,12.25,5),"motor pilot");
                for (int i=0;i<6;i++)
                {
                    double a=i*Math.PI/3;
                    rail=Cut(rail,CylinderBody(new V3(-15.5*Math.Sin(a),9.5,51.8+15.5*Math.Cos(a)),
                        Ey,3.25,5),"motor screw clearance");
                }
                // Camera and strain-relief shelf attaches from the outside of the gear plane.
                rail=Join(rail,Box(-58,28,33,38.5,52,58),"end equipment rail");
                rail=Join(rail,Box(-58,-51,24,38,52,58),"end equipment mounting tab");
            }
            SaveBodyPart(key,rail,Aluminum);
        }

        private void V3Bay(bool power)
        {
            Body2 shell=Cut(Box(-45,45,-31,31,-15,12.6),Box(-43,43,-29,29,-12.6,14),"bay cavity");
            for (int i=-1;i<=1;i+=2)
            {
                shell=Cut(shell,CylinderBody(new V3(-5,i*30,-1),Ey,3.3,5),"bay mount hole");
            }
            shell=Cut(shell,CylinderBody(new V3(-44,0,0),Ex,8.2,4.2),"motor lead entry");
            shell=Cut(shell,Box(42.5,45.5,-5,5,-12,6),"hinge loop entry relief");
            foreach(double x in new[]{-41.5,41.5})
            foreach(double y in new[]{-27.5,27.5})
            {
                shell=Join(shell,CylinderBody(new V3(x,y,7),Ez,6,11.2),"lid screw boss");
                shell=Cut(shell,CylinderBody(new V3(x,y,9.8),Ez,2.62,6),"lid pilot bore");
            }
            if(power)
            {
                foreach(double x in new[]{-27.0,21.0})
                    shell=Join(shell,Box(x-1.5,x+1.5,-19,19,-13,-9.5),"power module saddle");
            }
            else
            {
                foreach(double x in new[]{-28.0,4.0})
                {
                    shell=Join(shell,Box(x-1.5,x+1.5,-25,-2,-13,-7),"driver saddle");
                    shell=Join(shell,Box(x-1.5,x+1.5,6,24,-13,-6),"controller saddle");
                }
                shell=Join(shell,Box(21,30,-7,7,-13,-5.5),"RS485 saddle");
            }
            SaveBodyPart(power?"V3_PowerBay_Routed":"V3_ControlBay_Routed",shell,Blue);
            Body2 lid=Box(-45,45,-31,31,-1.2,1.2);
            foreach(double x in new[]{-41.5,41.5})
            foreach(double y in new[]{-27.5,27.5})
                lid=Cut(lid,CylinderBody(new V3(x,y,0),Ez,3.25,4.4),"cover clearance");
            SaveBodyPart("V3_BayCover_Drilled",lid,Appearance(.22,.56,.80,.42));
        }

        private void V3Library(string project)
        {
            string drafts=Path.Combine(project,"cad","motor_revision_20261103","solution_v3","cad_parts");
            string old=Path.Combine(project,"cad","solidworks","model","parts");
            Register("Gear45_Motor_D6D_Centered");
            Register("Gear45_Wheel_D8D_Centered");
            Register("CenterAxle_V3_D8_L104",Path.Combine(drafts,"CenterAxle_V3_D8_L104.SLDPRT"));
            Register("Bearing619_8_Envelope_19x8x6",Path.Combine(drafts,"Bearing619_8_Envelope_19x8x6.SLDPRT"));
            foreach (string part in new[] {"MotorEnvelope_D32p7_L21p7","EncoderEnvelope_D33p8_L13p8",
                    "Buck24to12_65x42x17","FuseTerminal_24x16x12","MC33926_50x30x12","STM32F411_53x22x10","RS485_25x18x9",
                    "CameraLensEnvelope_D18_L7"})
                Register(part,Path.Combine(old,part+".SLDPRT"));
            Wheel("V3_DrivenWheel_D60_W28_D18D",18.08,8.29);
            Wheel("V3_PassiveWheel_D60_W28_D24D",24.08,11.29);
            SaveBodyPart("V3_DriveHub_D18D_D8D",Cut(DProfile(18,8.25,32),DProfile(8.08,3.54,36),"drive hub bore"),Aluminum);
            Body2 shaft=CylinderBody(new V3(),Ez,8,74);
            shaft=Cut(shaft,Box(3.5,5,-5,5,-16.1,25.6),"drive shaft flat");
            SaveBodyPart("V3_DriveShaft_D8_Flat_L74",shaft,Aluminum);
            SaveBodyPart("V3_PassiveHub_BearingSeats_D24D",
                Cut(Cut(Cut(DProfile(24,11.25,28),CylinderBody(new V3(),Ez,8.3,32),"passive spindle clearance"),
                    CylinderBody(new V3(0,0,11.0),Ez,19.08,6.1),"right bearing"),
                    CylinderBody(new V3(0,0,-11.0),Ez,19.08,6.1),"left bearing"),Aluminum);
            CreateTube("V3_SpringGuide_OD21p8",21.8,8.10,25,Aluminum);
            V3Motor();
            Rail("V3_Rear_Drive_Rail_WireRelief",true,44.8,true);
            Rail("V3_Rear_Opposite_Rail_WireRelief",false,44.8,true);
            Rail("V3_Front_Drive_Rail_WireRelief",true,41.8,false);
            Rail("V3_Front_Opposite_Rail_WireRelief",false,41.8,false);
            V3Bay(true);
            V3Bay(false);
            CreateCameraHousingBody("V3_CameraShell",50,48,32,2,Green);
            CreateCameraBezel("V3_CameraBezel",48,32,2.4,Green);
            CreateTube("V3_Strainsleeve",14,7.2,16,Black);
            CreateCylinder("V3_Tether_D7",7,36,Gold);
            SaveBodyPart("Motor_M3_ScrewSimplified",
                Join(CylinderBody(new V3(0,0,-2.7),Ez,2.9,5.4),
                     CylinderBody(new V3(0,0,.95),Ez,5.2,2.1),"motor screw head"),Black);
            SaveBodyPart("Bay_M3_ScrewSimplified",
                Join(CylinderBody(new V3(0,0,-5),Ez,2.9,10),
                     CylinderBody(new V3(0,0,.95),Ez,5.2,2.1),"bay screw head"),Black);
            SaveBodyPart("Lid_M3_ScrewSimplified",
                Join(CylinderBody(new V3(0,0,-3.25),Ez,2.5,6.5),
                     CylinderBody(new V3(0,0,.95),Ez,5.2,2.1),"lid screw head"),Black);
            Register("V3_Motor_Lead");
        }

        public void BuildV3Parts(string project)
        {
            V3Library(project);
        }

        private Component2 V3Add(AssemblyDoc a,string key,string name,V3 c,V3 x,V3 y,V3 z)
        {
            if (V3.Cross(x,y).X*z.X+V3.Cross(x,y).Y*z.Y+V3.Cross(x,y).Z*z.Z < .999)
                throw new InvalidOperationException("Improper basis for "+name);
            return Add(a,key,name,c,x,y,z);
        }

        private void V3Side(AssemblyDoc a,V3 w,V3 hinge,int side)
        {
            string tag=side>0?"REAR":"FRONT";
            V3 u=(hinge-w).Unit();
            V3 n=V3.Cross(u,Ey)*side;
            V3 y=Ey*side;
            Func<double,double,double,V3> p=(xx,yy,zz)=>w+u*xx+y*yy+n*zz;
            Func<string,string,double,double,double,Component2> add=(key,name,x0,y0,z0)=>
                V3Add(a,key,tag+"_"+name,p(x0,y0,z0),u,y,n);
            string suffix="_WireRelief";
            add("V3_"+(side>0?"Rear":"Front")+"_Drive_Rail"+suffix,"DRIVE_RAIL",0,0,0);
            V3Add(a,"V3_"+(side>0?"Rear":"Front")+"_Opposite_Rail"+suffix,tag+"_OPPOSITE_RAIL",
                w,u,y*-1,n*-1);
            // Opposite rail is symmetric in local Z apart from its inward bay ledge.
            V3 gy=V3.Cross(y,n);
            V3Add(a,"V3_DrivenWheel_D60_W28_D18D",tag+"_WHEEL",w,n,gy,y);
            V3Add(a,"V3_DriveHub_D18D_D8D",tag+"_HUB",w,n,gy,y);
            V3Add(a,"V3_DriveShaft_D8_Flat_L74",tag+"_SHAFT",w,n,gy,y);
            AddAxis(a,"Bearing619_8_Envelope_19x8x6",tag+"_GEAR_BEARING",p(0,29.5,0),Ey);
            AddAxis(a,"Bearing619_8_Envelope_19x8x6",tag+"_OUTER_BEARING",p(0,-23,0),Ey);
            V3Add(a,"Gear45_Wheel_D8D_Centered",tag+"_WHEEL_GEAR",p(0,22,0),n,gy,y);
            V3Add(a,"Gear45_Motor_D6D_Centered",tag+"_MOTOR_GEAR",p(0,22,45),n,gy,y);
            V3Add(a,"JGB37_Gearbox_Eccentric6p8",tag+"_GEARBOX",p(0,8,45),n,gy,y);
            V3Add(a,"Motor_Output_D6_Flat",tag+"_OUTPUT_SHAFT",p(0,8,45),n,gy,y);
            AddAxis(a,"MotorEnvelope_D32p7_L21p7",tag+"_MOTOR",p(0,-26.85,51.8),Ey);
            AddAxis(a,"EncoderEnvelope_D33p8_L13p8",tag+"_ENCODER",p(0,-44.6,51.8),Ey);
            add(side>0?"V3_PowerBay_Routed":"V3_ControlBay_Routed","BAY",87,0,1);
            add("V3_BayCover_Drilled","COVER",87,0,14.8);
            add("V3_Motor_Lead","MOTOR_LEAD",0,0,0);
            foreach(double x in new[]{-41.5,41.5})
            foreach(double yy in new[]{-27.5,27.5})
                AddAxis(a,"Lid_M3_ScrewSimplified",tag+"_COVER_BOLT",p(87+x,yy,16.1),n);
            for(int i=0;i<6;i++)
            {
                double angle=i*Math.PI/3;
                AddAxis(a,"Motor_M3_ScrewSimplified",tag+"_MOTOR_BOLT_"+i,
                    p(15.5*Math.Sin(angle),11.1,51.8+15.5*Math.Cos(angle)),y);
            }
            foreach(int s in new[]{-1,1})
                AddAxis(a,"Bay_M3_ScrewSimplified",tag+"_BAY_BOLT_"+s,p(82,38.6*s,0),y*s);
            if (side>0)
            {
                add("Buck24to12_65x42x17","BUCK",84,0,0);
                add("FuseTerminal_24x16x12","FUSE",110,0,-20);
                V3Add(a,"V3_Strainsleeve",tag+"_GLAND",p(-55,17,55),n,y,u*-1);
                AddAxis(a,"V3_Tether_D7",tag+"_TETHER",p(-66,17,55),u);
            }
            else
            {
                add("MC33926_50x30x12","DRIVER",74,-13,0);
                add("STM32F411_53x22x10","CONTROL",75.5,15,0);
                add("RS485_25x18x9","RS485",115,0,0);
                V3Add(a,"V3_CameraShell","FRONT_CAMERA_SHELL",p(-55,0,55),u*-1,y*-1,n);
                V3Add(a,"V3_CameraBezel","FRONT_CAMERA_BEZEL",p(-81.2,0,55),u*-1,y*-1,n);
                AddAxis(a,"CameraLensEnvelope_D18_L7","FRONT_LENS",p(-83.5,0,55),u);
            }
        }

        public string RunV3(string project,double opening,string station)
        {
            V3Library(project);
            string pipeKey="TestPipe_ID"+_pipeTag;
            CreateTube(pipeKey,_pipeId+4,_pipeId,540,Appearance(.40,.65,.82,.85));
            string springL="SpringSeated_"+station+"_L";
            string springR="SpringSeated_"+station+"_R";
            string route=station=="ID160"?"LoopClear2_":"LoopClear_";
            Register(springL);
            Register(springR);
            Register("V3_Power"+route+station);
            Register("V3_Signal"+route+station);
            var opened=new List<string>();
            foreach (string path in _partFiles.Values)
            {
                int e=0,w=0;
                ModelDoc2 part=_sw.OpenDoc6(path,1,1,"",ref e,ref w);
                if (part==null || e!=0) throw new InvalidOperationException(path+" load "+e);
                opened.Add(part.GetTitle());
            }
            ModelDoc2 model=(ModelDoc2)_sw.NewDocument(_asmTemplate,0,0,0);
            AssemblyDoc a=(AssemblyDoc)model;
            double radial=opening>0?165*Math.Cos(opening*Math.PI/360)/2:
                Math.Sqrt(_pipeId*_pipeId/4-14*14)-30;
            double half=Math.Sqrt(165*165-4*radial*radial);
            V3 h=new V3(0,0,radial);
            Add(a,pipeKey,"AUDIT_PIPE_"+_pipeTag,new V3(27,0,0),Ey,Ez,Ex);
            V3Side(a,new V3(-half,0,-radial),h,1);
            V3Side(a,new V3(half,0,-radial),h,-1);
            Add(a,"V3_Power"+route+station,"HINGE_POWER_LOOP",new V3(),Ex,Ey,Ez);
            Add(a,"V3_Signal"+route+station,"HINGE_SIGNAL_LOOP",new V3(),Ex,Ey,Ez);
            AddAxis(a,"V3_PassiveWheel_D60_W28_D24D","CENTER_PASSIVE_WHEEL",h,Ey);
            AddAxis(a,"V3_PassiveHub_BearingSeats_D24D","CENTER_HUB",h,Ey);
            AddAxis(a,"CenterAxle_V3_D8_L104","CENTER_AXLE",h,Ey);
            double delta=Math.Atan2(2*radial,half);
            double phiOffset=(2520-360*(6.72675026123302+20.0/360))*Math.PI/360;
            double rotation=Math.PI/2-delta-phiOffset;
            V3 sx=new V3(Math.Cos(rotation),0,Math.Sin(rotation));
            V3 sz=new V3(-Math.Sin(rotation),0,Math.Cos(rotation));
            foreach(int s in new[]{-1,1})
            {
                AddAxis(a,"Bearing619_8_Envelope_19x8x6","CENTER_BEARING_"+s,h+Ey*(11*s),Ey);
                AddAxis(a,"V3_SpringGuide_OD21p8","CENTER_GUIDE_"+s,h+Ey*(27*s),Ey);
                string spring=s>0?springR:springL;
                V3Add(a,spring,"CENTER_SPRING_"+s,h+Ey*(16*s),sx*(-s),sz,Ey*s);
            }
            model.ClearSelection2(true);
            if (!model.ForceRebuild3(false)) throw new InvalidOperationException("Assembly rebuild failed");
            model.ShowNamedView2("",7);
            model.ViewZoomtofit2();
            string output=Path.Combine(_root,"V3_Robot_"+station+".SLDASM");
            if(model.SaveAs3(output,0,1)!=0)throw new InvalidOperationException("Assembly save failed");
            if(!model.SaveBMP(Path.Combine(_root,station+"_with_pipe.bmp"),1500,900))
                throw new InvalidOperationException("Preview save failed");
            _sw.CloseDoc(model.GetTitle());
            foreach(string title in opened) _sw.CloseDoc(title);
            return output;
        }
    }

    internal static class BuildV3Assembly
    {
        [STAThread]
        public static int Main(string[] args)
        {
            try
            {
                var sw=(SldWorks)Marshal.GetActiveObject("SldWorks.Application.34");
                string project=Path.GetFullPath(args[0]);
                string root=Path.Combine(project,"cad","motor_revision_20261103","native_v3");
                if(args[1]=="--parts-only")
                {
                    new Generator(sw,root,150).BuildV3Parts(project);
                    return 0;
                }
                double pipe=double.Parse(args[1],CultureInfo.InvariantCulture);
                double opening=double.Parse(args[3],CultureInfo.InvariantCulture);
                Console.WriteLine(new Generator(sw,root,pipe).RunV3(project,opening,args[2]));
                return 0;
            }
            catch(Exception e) { Console.Error.WriteLine(e);return 1; }
        }
    }
}
