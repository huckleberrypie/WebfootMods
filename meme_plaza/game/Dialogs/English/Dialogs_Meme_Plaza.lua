-- What is said in Meme_Plaza. The part <font=ArialBold>Name:</font> becomes the name on the panel.
-- ArialGreen is for thoughts and for notes of the game.

local function says(who, words) return "<font=ArialBold>" .. who .. ":</font> " .. words end
local function thinks(words) return "<font=ArialGreen>" .. words .. "</font>" end

Dialogs = {
    Welcome_1 = says("MemeBot", "Beep. Such visitor. Very detective. Wow."),
    Welcome_2 = says("Kit", "Um... hello? Are you a radio?"),
    Welcome_3 = says("MemeBot", "I am MemeBot. I receive jokes that have not been invented yet. Walk around! Everybody here has caught one."),

    Bot_Chart_1 = says("MemeBot", "Look at my chart. The line goes up. This is called stonks."),
    Bot_Chart_2 = says("Kit", "I think there's a letter wrong. And the line has no numbers."),
    Bot_Chart_3 = says("MemeBot", "The line does not mind."),
    Bot_Egg_Hint = says("MemeBot", "There is a golden egg in the coop. The gate has a plate in front of it, with writing on it. Nobody ever reads the writing."),
    Bot_Egg_Found = says("MemeBot", "You carry the golden egg. Achievement unlocked. Please imagine a short, happy tune."),
    Bot_Dance = says("MemeBot", "And now I will dance. In ninety years, this will be how people send letters."),
    Bot_Dance_End = says("MemeBot", "Like, share, and tell your chickens."),

    Millie_1 = says("Aunt Millie", "Hold on, Kit! It's dangerous to go snooping alone. Take this."),
    Millie_2 = says("Kit", "It's a wooden spoon."),
    Millie_3 = says("Aunt Millie", "It has seen things, that spoon."),
    Millie_Later = says("Aunt Millie", "Waste not, want not. And don't you believe anybody about that cake."),

    Cake_1 = thinks("They said there would be cake when the case is solved. This one is made of plaster."),
    Cake_2 = says("Kit", "Somebody has been lying about this cake!"),

    Roger_1 = says("Roger", "This is fine."),
    Roger_2 = says("Kit", "Roger! The floor is on fire!"),
    Roger_3 = says("Roger", "It's cozy. The cocoa stays warm. Everything is going according to plan."),
    Fire = thinks("A small fire. It has been burning since somebody said that everything was fine."),

    Ruthie_1 = says("Ruthie", "Kit, look! Is this a pigeon?"),
    Ruthie_2 = says("Kit", "That's a chicken, Ruthie."),
    Ruthie_3 = says("Ruthie", "It has wings, and it stares at me as if I owed it bread. I'm calling it a pigeon."),
    Pigeon_1 = says("Pigeon", "Coo."),
    Pigeon_2 = thinks("It's doing that on purpose."),

    Charlie_1 = says("Charlie", "Hello there!"),
    Charlie_2 = says("Kit", "... Hello, Charlie?"),
    Charlie_3 = says("Charlie", "No, no. You're supposed to say something with \"General\" in it. We'll practice."),

    Hendrick_1 = says("Uncle Hendrick", "One does not simply walk into the chicken coop."),
    Hendrick_2 = says("Kit", "Why not?"),
    Hendrick_3 = says("Uncle Hendrick", "Because the gate is shut, girl! In my day we had no gate. We had to walk to the hens uphill, both ways."),
    Hendrick_Later = says("Uncle Hendrick", "Hmpf. It seems that one does simply walk into it."),
    Gate = says("Uncle Hendrick", "You read the label? Nobody reads the label!"),

    Stirling_1 = says("Stirling", "I have a plan for the coop. It has eleven steps. Come over to the yellow plate and I'll explain it, slowly and calmly."),
    Stirling_Later = says("Stirling", "Well... at least I'm near the chickens now."),
    Plan_1 = says("Stirling", "Now, everybody stay calm. Step one: we wait. Step two: we go on waiting. I worked out our chances: thirty-three and a third percent, which is a lot of threes."),
    Plan_2 = says("Kit", "That sounds better than usual. And step three?"),
    Plan_3 = says("Stirling", "Oh, never mind the steps!"),
    Plan_Charge = "<font=ArialBold>STIIIIRLING HOOOOOWARD!</font>",
    Plan_4 = says("Kit", "... He just ran in."),
    Plan_Board = thinks("Stirling's plan. Steps four to eleven all say \"stay calm\"."),

    Egg_Sign = thinks("\"All your eggs are belong to us.\" Either the hens have learned to write, or somebody needs a new dictionary."),
    Egg_1 = says("Kit", "A golden egg! It was right here the whole time."),
    Egg_2 = thinks("Achievement unlocked: You Read the Label."),
    Eggs_Count = "<font=ArialGreen>The egg counter says %d.</font>",
    Eggs_1 = says("Kit", "The counter! It's over nine thousand!"),
    Eggs_2 = says("Ruthie", "What? Nine thousand? That can't be right! Those hens need a holiday."),

    Chart = thinks("The line goes up. It doesn't say what of. Everybody seems very happy about it."),
    Monument = says("Kit", "\"The last doughnut. It was round. It was loved.\" I could stand on the red plate and pay my respects."),
    Respects = "<font=ArialGreen>You have paid your respects. So far: %d respect%s.</font>",

    House_1 = says("Kit", "I can see my house from up here!"),
    House_2 = thinks("I can't, really. But somebody has to say it."),
    Corner = says("Kit", "Nobody puts a Kittredge in a corner. I walked here by myself."),
}