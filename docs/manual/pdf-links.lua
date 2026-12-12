-- Links for the PDF (#267). In the chapters a link is a path that works on GitHub; in the one PDF those
-- files aren't there. A link to a chapter (04-reads-filtering.md) becomes a link to its heading in the
-- PDF, one to a heading in it (….md#some-heading) to that heading, and one to another file of the repo
-- (../../operations/…) its page on GitHub. build.sh stops on any link this leaves pointing at a file.
local GITHUB = "https://github.com/RichStanton/GRACy/blob/master/"

local chapters = {}   -- "04-reads-filtering.md" -> its heading's id
for _, path in ipairs(PANDOC_STATE.input_files) do
  local file = io.open(path)
  local title = pandoc.read(file:read("l"), "markdown").blocks[1]
  file:close()
  chapters[path:match("[^/]+$")] = title.identifier
end

function Link(link)
  local name, anchor = link.target:match("^([^/#]+%.md)#?(.*)$")
  if chapters[name] then
    link.target = "#" .. (anchor ~= "" and anchor or chapters[name])
  elseif link.target:match("^%.%./%.%./") then
    link.target = GITHUB .. link.target:sub(7)
  end
  return link
end
