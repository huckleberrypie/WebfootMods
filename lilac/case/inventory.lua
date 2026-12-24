-- The six pieces of evidence, for the evidence screen. The names are those of the variables, without "Item_".
-- _Type is the page: Testimony, Fact or Physical. _Proof marks what leads to Uncle Hendrick: four pieces do, and the player needs three (proofs in mod.xml).

InventoryItemNames = { "lilac_Letter", "lilac_Stick", "lilac_Sprig", "lilac_Pictures", "lilac_Ink", "lilac_Blotter" }

InventoryItems = {
    lilac_Letter_Type = "Physical",
    lilac_Letter_Label = Dialogs.Letter_Label,
    lilac_Letter_Description = Dialogs.Letter_Text,

    lilac_Stick_Type = "Testimony",
    lilac_Stick_Label = Dialogs.Stick_Label,
    lilac_Stick_Description = Dialogs.Stick_Text,
    lilac_Stick_Proof = true,

    lilac_Sprig_Type = "Testimony",
    lilac_Sprig_Label = Dialogs.Sprig_Label,
    lilac_Sprig_Description = Dialogs.Sprig_Text,
    lilac_Sprig_Proof = true,

    lilac_Pictures_Type = "Testimony",
    lilac_Pictures_Label = Dialogs.Pictures_Label,
    lilac_Pictures_Description = Dialogs.Pictures_Text,

    lilac_Ink_Type = "Fact",
    lilac_Ink_Label = Dialogs.Ink_Label,
    lilac_Ink_Description = Dialogs.Ink_Text,
    lilac_Ink_Proof = true,

    lilac_Blotter_Type = "Physical",
    lilac_Blotter_Label = Dialogs.Blotter_Label,
    lilac_Blotter_Description = Dialogs.Blotter_Text,
    lilac_Blotter_Proof = true,
}
