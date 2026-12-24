-- An add-on: it runs after the game's own script of the same name, which stays as it is. MemeBot stands on the lawn and
-- shows the way. TestSpawn02 is a node of the front yard that no script of the game uses.

-- Only in the six mysteries of the game, whose names are numbers. A mystery of another package tells a story of its own.
if type(LuaVar.Number_Mystery) == "string" then return end

local before = Area.OnLoad                      -- what the game does, and other packages
function Area.OnLoad()
    if before then before() end
    ActorAddNamed3D("Meme_Plaza_Bot", "MemeBot", "TestSpawn02")
end

function Area.MemeBot_OnTap()
    FaceActor3D("Player", "MemeBot")
    FaceActor3D("MemeBot", "Player")
    AnimLoop3D("MemeBot", "Wave")
    Dialog("<font=ArialBold>MemeBot:</font> Beep. Such front yard. Come and see my plaza! It is very flat.")
    AnimLoop3D("MemeBot", "Stand")
    AreaGo3D("Meme_Plaza", "Entry01")
end