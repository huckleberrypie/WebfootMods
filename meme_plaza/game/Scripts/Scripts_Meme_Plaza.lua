-- The script of the area Meme_Plaza. The game runs it each time that Kit arrives, and Area, Traps and Dialogs are empty then.
-- The names of nodes ("Spawn_Roger", "Trap_Eggs" ...) are the names of the objects in source/meme_plaza.blend.

local charged = LuaVar.Flag_Meme_Plaza_Charged  -- Stirling has carried out his plan
local eggs = 0                                  -- for the egg counter; forgotten when Kit leaves

-- Kit and somebody else look at each other
local function meet(name)
    FaceActor3D("Player", name)
    FaceActor3D(name, "Player")
end

-- Shows several texts, one after the other
local function talk(...)
    for _, words in ipairs({ ... }) do Dialog(words) end
end

----------------------------------------------------------------------------------------------------------------------
-- Arriving

-- Before anything can be seen. Nothing in here may wait.
function Area.PreLoad()
    AreaSkyDay3D()
end

-- The picture is still black: people and things are put in their places.
function Area.OnLoad()
    ActorAddNamed3D("Meme_Plaza_Bot", "MemeBot", "Spawn_MemeBot")   -- type, name here, place
    ActorAddNamed3D("AuntMillie", "AuntMillie", "Spawn_AuntMillie")
    ActorAddNamed3D("Roger", "Roger", "Spawn_Roger")
    ActorAddNamed3D("Ruthie", "Ruthie", "Spawn_Ruthie")
    ActorAddNamed3D("Chicken", "Pigeon", "Spawn_Pigeon")
    ActorAddNamed3D("Charlie", "Charlie", "Spawn_Charlie")
    ActorAddNamed3D("UncleHendrick", "UncleHendrick", "Spawn_Hendrick")
    ActorAddNamed3D("Chicken", "Hen1", "Spawn_Hen1")
    ActorAddNamed3D("Chicken", "Hen2", "Spawn_Hen2")
    ActorAddNamed3D("Stirling", "Stirling", charged and "Waypoint_Charge2" or "Spawn_Stirling")

    -- What Kit did on an earlier visit
    if LuaVar.Flag_Meme_Plaza_Gate then NodeRemove3D("Gate") end
    if LuaVar.Item_Meme_Plaza_Egg > 0 then NodeRemove3D("Item_Meme_Plaza_Egg") end
end

-- The picture is there. On the first visit the cameras show the place, then MemeBot says hello.
function Area.PostLoad()
    if LuaVar.Flag_Meme_Plaza_Seen then return end
    LuaVar.Flag_Meme_Plaza_Seen = true
    CameraAttachToNode3D("Camera_Tower")
    Pause(2200)                                 -- takes 4.4 seconds: all times are twice as long as the number says
    CameraAttachToNode3D("Camera_Stage")
    AnimLoop3D("MemeBot", "Wave")
    talk(Dialogs.Welcome_1, Dialogs.Welcome_2, Dialogs.Welcome_3)
    AnimLoop3D("MemeBot", "Stand")
    CameraFollowActor3D("Player")
end

----------------------------------------------------------------------------------------------------------------------
-- People: Area["<name>_OnTap"], or Area.<name>_OnTap

local asked = 0
function Area.MemeBot_OnTap()
    meet("MemeBot")
    asked = asked % 3 + 1
    if asked == 1 then
        talk(Dialogs.Bot_Chart_1, Dialogs.Bot_Chart_2, Dialogs.Bot_Chart_3)
    elseif asked == 2 then
        Dialog(LuaVar.Item_Meme_Plaza_Egg > 0 and Dialogs.Bot_Egg_Found or Dialogs.Bot_Egg_Hint)
    else
        Dialog(Dialogs.Bot_Dance)
        CameraAttachToNode3D("Camera_Stage")
        FaceNode3D("MemeBot", "Camera_Stage")
        AnimLoop3D("MemeBot", "Dance")
        Pause(5200)
        AnimLoop3D("MemeBot", "Stand")
        CameraFollowActor3D("Player")
        Dialog(Dialogs.Bot_Dance_End)
    end
end

function Area.AuntMillie_OnTap()
    FaceActor3D("Player", "AuntMillie")
    if LuaVar.Item_Meme_Plaza_Spoon > 0 then
        Dialog(Dialogs.Millie_Later)
        return
    end
    Dialog(Dialogs.Millie_1)
    ItemGive("Item_Meme_Plaza_Spoon")           -- the note "Received ..." comes by itself
    talk(Dialogs.Millie_2, Dialogs.Millie_3)
end

function Area.Roger_OnTap()
    meet("Roger")
    CameraAttachToNode3D("Camera_Fire")
    talk(Dialogs.Roger_1, Dialogs.Roger_2, Dialogs.Roger_3)
    CameraFollowActor3D("Player")
end

function Area.Ruthie_OnTap()
    meet("Ruthie")
    Dialog(Dialogs.Ruthie_1)
    FaceActor3D("Ruthie", "Pigeon")
    talk(Dialogs.Ruthie_2, Dialogs.Ruthie_3)
end

function Area.Pigeon_OnTap()
    meet("Pigeon")
    talk(Dialogs.Pigeon_1, Dialogs.Pigeon_2)
end

function Area.Charlie_OnTap()
    meet("Charlie")
    talk(Dialogs.Charlie_1, Dialogs.Charlie_2, Dialogs.Charlie_3)
end

function Area.UncleHendrick_OnTap()
    meet("UncleHendrick")
    if LuaVar.Flag_Meme_Plaza_Gate then
        Dialog(Dialogs.Hendrick_Later)
    else
        talk(Dialogs.Hendrick_1, Dialogs.Hendrick_2, Dialogs.Hendrick_3)
    end
end

function Area.Stirling_OnTap()
    meet("Stirling")
    Dialog(charged and Dialogs.Stirling_Later or Dialogs.Stirling_1)
end

----------------------------------------------------------------------------------------------------------------------
-- Things. A name with a question mark belongs to an invisible region, and the mark is part of the name.

function Area.Cake_OnTap()
    CameraAttachToNode3D("Camera_Table")
    talk(Dialogs.Cake_1, Dialogs.Cake_2)
    CameraFollowActor3D("Player")
end

Area["?Fire_OnTap"] = function() Dialog(Dialogs.Fire) end
function Area.Chart_OnTap() Dialog(Dialogs.Chart) end
function Area.Egg_Sign_OnTap() Dialog(Dialogs.Egg_Sign) end
function Area.Plan_Board_OnTap() Dialog(Dialogs.Plan_Board) end
function Area.Monument_OnTap() Dialog(Dialogs.Monument) end

-- A mesh with a name that begins with Item_: Kit takes it. This runs right after it.
function Area.Item_Meme_Plaza_Egg_OnTap()
    talk(Dialogs.Egg_1, Dialogs.Egg_2)
end

----------------------------------------------------------------------------------------------------------------------
-- Traps: for each mesh Trap_X the table needs X_Type, X_Usage, X_Appear and X_OnUse

Traps = {}

-- NonContinuous: each time that Kit steps in
Traps.Exit_Type = "Code"
Traps.Exit_Usage = "NonContinuous"
Traps.Exit_Appear = true
function Traps.Exit_OnUse()
    AreaGo3D("FrontYard", "TestSpawn03")        -- area, node where Kit arrives
end

Traps.House_Type = "Code"
Traps.House_Usage = "NonContinuous"
Traps.House_Appear = true
function Traps.House_OnUse()
    CameraAttachToNode3D("Camera_Tower")
    talk(Dialogs.House_1, Dialogs.House_2)
    CameraFollowActor3D("Player")
end

-- Once: a single time on each visit. This one stays away as soon as Stirling has run.
Traps.Plan_Type = "Code"
Traps.Plan_Usage = "Once"
Traps.Plan_Appear = not charged
function Traps.Plan_OnUse()
    meet("Stirling")
    talk(Dialogs.Plan_1, Dialogs.Plan_2, Dialogs.Plan_3)
    CameraAttachToNode3D("Camera_Coop")
    DialogInstant(Dialogs.Plan_Charge)          -- does not wait
    AnimLoop3D("Stirling", "Walk")
    FaceNode3D("Stirling", "Waypoint_Charge1")
    MoveToNode3D("Stirling", "Waypoint_Charge1", 5)     -- 3 is a walk, 5 a run
    -- Between BatchBegin and BatchExecute, commands for different people run side by side.
    BatchBegin()
    FaceNode3D("Stirling", "Waypoint_Charge2")
    MoveToNode3D("Stirling", "Waypoint_Charge2", 5)
    AnimLoop3D("Stirling", "Stand")
    for hen, node in pairs({ Hen1 = "Waypoint_Hen1", Hen2 = "Waypoint_Hen2" }) do
        ActorPause3D(hen, 300)
        FaceNode3D(hen, node)
        AnimLoop3D(hen, "Walk")
        MoveToNode3D(hen, node, 3)
        AnimLoop3D(hen, "Stand")
    end
    BatchExecute()
    DialogClear()
    CameraFollowActor3D("Player")
    Dialog(Dialogs.Plan_4)
    charged = true
    LuaVar.Flag_Meme_Plaza_Charged = true
end

-- Activate: when the player presses the button for using things
Traps.Respects_Type = "Code"
Traps.Respects_Usage = "Activate"
Traps.Respects_Appear = true
function Traps.Respects_OnUse()
    LuaVar.Number_Meme_Plaza_Respects = LuaVar.Number_Meme_Plaza_Respects + 1
    local n = LuaVar.Number_Meme_Plaza_Respects
    Dialog(string.format(Dialogs.Respects, n, n == 1 and "" or "s"))
end

-- ActivateOnce: the same, but a single time
Traps.Gate_Type = "Code"
Traps.Gate_Usage = "ActivateOnce"
Traps.Gate_Appear = not LuaVar.Flag_Meme_Plaza_Gate
function Traps.Gate_OnUse()
    CameraAttachToNode3D("Camera_Coop")
    Pause(500)
    NodeRemove3D("Gate")                        -- cannot be seen or touched any more
    LuaVar.Flag_Meme_Plaza_Gate = true
    Pause(900)
    FaceActor3D("Player", "UncleHendrick")      -- turn first: the camera looks where Kit looks when it goes back to her
    CameraFollowActor3D("Player")
    Dialog(Dialogs.Gate)
end

-- Continuous: thirty times in a second while Kit stands there. She cannot walk on while it waits for something,
-- so it has to be short most of the time.
Traps.Eggs_Type = "Code"
Traps.Eggs_Usage = "Continuous"
Traps.Eggs_Appear = true
function Traps.Eggs_OnUse()
    if eggs > 9000 then return end
    eggs = eggs + 75 + Random(50)               -- Random(50) is a number from 1 to 50
    DialogInstant(string.format(Dialogs.Eggs_Count, eggs))
    if eggs > 9000 then
        DialogClear()
        talk(Dialogs.Eggs_1, Dialogs.Eggs_2)
    end
end

Traps.Corner_Type = "Code"
Traps.Corner_Usage = "Once"
Traps.Corner_Appear = true
function Traps.Corner_OnUse()
    Dialog(Dialogs.Corner)
end

----------------------------------------------------------------------------------------------------------------------
-- Birds, every four to nine seconds

AmbientSounds = { Sounds.bird_01, Sounds.bird_02, Sounds.bird_03 }
Area.AmbientIntervalMin = 4
Area.AmbientIntervalMax = 9