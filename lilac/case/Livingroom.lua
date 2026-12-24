-- The living room: Uncle Hendrick, his dog and the desk. The mystery is solved here.
-- Uncle Hendrick sits in his chair already: he belongs to the model of the room.

function Area.OnLoad()
    ActorAdd3D("Inky", "Spawn_InkyMys2")
end

-- The place is loaded again after the evidence screen and after a question. So the answers arrive here.
function Area.PostLoad()
    if ConfrontationIsEnding() == 1 then
        if ConfrontationIsCanceled() == 1 then return end       -- "Never mind"
        if EvidenceIsCorrect() == 1 then
            Dialog(Dialogs.Hendrick_Right_1)
            Dialog(Dialogs.Kit_Right)
            Dialog(Dialogs.Hendrick_Right_2)
            MysteryEndingShow()                                 -- the pages of mod.xml, then the sheet
        else
            LuaVar.Number_FailedConfronts = LuaVar.Number_FailedConfronts + 1
            Dialog(Dialogs.Hendrick_Wrong)
            Dialog(Dialogs.Kit_Wrong)
        end
    elseif QuestionIsEnding() == 1 and QuestionGet() == "lilac_Mirror" then
        if QuestionIsCanceled() == 1 then
            Dialog(Dialogs.Kit_Blotter_Leave)
        elseif QuestionIsAnswerCorrect() == 1 then
            Dialog(Dialogs.Kit_Blotter_2)
            ItemGive("Item_lilac_Blotter")
            GotEvidence()
        else
            Dialog(Dialogs.Kit_Blotter_Wrong)
        end
    end
end

function Area.UncleHendrick_OnTap()
    if ConfrontationIsStarting() == 1 then
        Dialog(Dialogs.Hendrick_Prove)
        SolveModeShow("Uncle Hendrick")                         -- the evidence screen
    elseif LuaVar.Item_lilac_Letter == 0 then
        Dialog(Dialogs.Hendrick_Early)
    elseif LuaVar.Item_lilac_Ink == 0 then
        Dialog(Dialogs.Kit_AskHendrick)
        Dialog(Dialogs.Hendrick_Ink_1)
        Dialog(Dialogs.Kit_Ink)
        Dialog(Dialogs.Hendrick_Ink_2)
        ItemGive("Item_lilac_Ink")
        GotEvidence()
    else
        Dialog(Dialogs.Hendrick_Later)
    end
end

function Area.Inky_OnTap()
    if LuaVar.Item_lilac_Sprig > 0 then Dialog(Dialogs.Inky_Smell) else InkyTapping() end
end

Area["?Extra_SewingDesk_OnTap"] = function()                    -- names with a "?" need this form
    if LuaVar.Item_lilac_Letter == 0 then
        Dialog(Dialogs.Kit_Desk_Early)
    elseif LuaVar.Item_lilac_Blotter == 0 then
        Dialog(Dialogs.Kit_Blotter_1)
        QuestionShow("lilac_Mirror")                            -- see questions.lua, the answer arrives in PostLoad
    else
        Dialog(Dialogs.Kit_Desk_Later)
    end
end
