-- The front yard: Mrs. Howard and Ruthie.

function Area.OnLoad()
    ActorAdd3D("MrsHoward", "Spawn_Mys1MrsHoward")
    ActorAdd3D("Ruthie", "Spawn_RuthieMys5")
end

function Area.MrsHoward_OnTap()
    FaceActor3D("Player", "MrsHoward")
    FaceActor3D("MrsHoward", "Player")
    if ConfrontationIsStarting() == 1 then
        Dialog(Dialogs.Howard_NotMe)
    elseif LuaVar.Item_lilac_Letter == 0 then
        Dialog(Dialogs.Howard_Early)
    elseif LuaVar.Item_lilac_Sprig == 0 then
        Dialog(Dialogs.Kit_AskHoward)
        Dialog(Dialogs.Howard_Sprig_1)
        Dialog(Dialogs.Kit_Sprig)
        Dialog(Dialogs.Howard_Sprig_2)
        ItemGive("Item_lilac_Sprig")
        GotEvidence()
    else
        Dialog(Dialogs.Howard_Later)
    end
end

function Area.Ruthie_OnTap()
    FaceActor3D("Player", "Ruthie")
    FaceActor3D("Ruthie", "Player")
    if ConfrontationIsStarting() == 1 then
        Dialog(Dialogs.Ruthie_NotMe)
    elseif LuaVar.Item_lilac_Letter == 0 then
        Dialog(Dialogs.Ruthie_Early)
    elseif LuaVar.Item_lilac_Pictures == 0 then
        Dialog(Dialogs.Kit_AskRuthie)
        Dialog(Dialogs.Ruthie_Pictures_1)
        Dialog(Dialogs.Ruthie_Pictures_2)
        ItemGive("Item_lilac_Pictures")
        GotEvidence()
    else
        Dialog(Dialogs.Ruthie_Later)
    end
end

-- The ways out of the yard. Only the front door stays open.
for _, way in ipairs({ "BackYard01", "BackYard02", "HoboJungle02", "School_Outside02", "ToRogerStreet", "ToRuthieStreet" }) do
    Traps[way .. "_OnUse"] = function() Dialog(Dialogs.Kit_StayHere) end
end
