-- The clue book. It is read each time that the player opens it, and each DialogInstant is one line.

local V = LuaVar

if V.Item_lilac_Letter == 0 then
    DialogInstant(Dialogs.Note_Letter)
else
    local found = V.Item_lilac_Stick + V.Item_lilac_Sprig + V.Item_lilac_Ink + V.Item_lilac_Blotter
    DialogInstant(Dialogs.Note_Who)
    if V.Item_lilac_Stick == 0 then DialogInstant(Dialogs.Note_Stirling) end
    if V.Item_lilac_Ink == 0 then DialogInstant(Dialogs.Note_Hendrick) end
    if V.Item_lilac_Blotter == 0 then DialogInstant(Dialogs.Note_Desk) end
    if V.Item_lilac_Sprig == 0 then DialogInstant(Dialogs.Note_Howard) end
    if V.Item_lilac_Pictures == 0 then DialogInstant(Dialogs.Note_Ruthie) end
    if found >= 3 then DialogInstant(Dialogs.Note_Prove) end
end
