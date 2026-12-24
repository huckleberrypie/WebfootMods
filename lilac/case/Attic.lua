-- The attic: the letter under the pillow, and Stirling.
-- This runs after the script that the game has for the attic. What has the same name in both is replaced by this one.

-- Each time that Kit comes in, before the picture appears
function Area.OnLoad()
    ActorAdd3D("Stirling", "TestSpawn01")
end

-- After that, as soon as the player sees the place
function Area.PostLoad()
    if not LuaVar.Flag_lilac_Began then
        LuaVar.Flag_lilac_Began = true
        Dialog(Dialogs.Kit_Morning)
    end
end

function Area.KitBed_OnTap()
    if LuaVar.Item_lilac_Letter > 0 then
        Dialog(Dialogs.Kit_Bed)
        return
    end
    Dialog(Dialogs.Kit_Letter_1)
    Dialog(Dialogs.Letter)
    Dialog(Dialogs.Kit_Letter_2)
    ItemGive("Item_lilac_Letter")
    GotEvidence()                   -- the sound, and one more on the sheet at the end
end

function Area.Stirling_OnTap()
    FaceActor3D("Player", "Stirling")
    FaceActor3D("Stirling", "Player")
    if ConfrontationIsStarting() == 1 then          -- Solve Mode is on: Kit accuses him
        Dialog(Dialogs.Stirling_NotMe)
    elseif LuaVar.Item_lilac_Letter == 0 then
        Dialog(Dialogs.Stirling_Early)
    elseif LuaVar.Item_lilac_Stick == 0 then
        Dialog(Dialogs.Kit_AskStirling)
        Dialog(Dialogs.Stirling_Stick_1)
        Dialog(Dialogs.Kit_Stick)
        Dialog(Dialogs.Stirling_Stick_2)
        ItemGive("Item_lilac_Stick")
        GotEvidence()
    else
        Dialog(Dialogs.Stirling_Later)
    end
end
