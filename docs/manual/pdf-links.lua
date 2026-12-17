-- Links for the PDF (#267, #370). In the chapters a link is a path that works on GitHub; in the one PDF
-- those files aren't there. build.sh reads each chapter on its own (pandoc's --file-scope), so its
-- headings' ids start with its file's name ("de-novo-assembly.md__warnings") and pandoc already points a
-- link to a heading (….md#some-heading, or #some-heading in the same chapter) at the right chapter's one,
-- even where chapters share a heading's name. This filter does the rest: a link to a whole chapter
-- (04-reads-filtering.md) goes to its title, and one to another file of the repo (../../operations/…) to its
-- page on GitHub. build.sh stops on any link this leaves pointing at a file, and typst on one to a heading
-- that isn't there.
local GITHUB = "https://github.com/RichStanton/GRACy-NG/blob/master/"

function Pandoc(doc)
  local titles = {}   -- "reads-filtering.md" -> its title's id, "reads-filtering.md__4.-reads-filtering"
  doc:walk({
    Header = function(header)
      local chapter = header.identifier:match("^(.-)__")
      if header.level == 1 and chapter then
        titles[chapter] = header.identifier
      end
    end,
  })
  return doc:walk({
    Link = function(link)
      local chapter = link.target:match("^#(.*)$")
      if chapter and titles[chapter] then
        link.target = "#" .. titles[chapter]
      elseif link.target:match("^%.%./%.%./") then
        link.target = GITHUB .. link.target:sub(7)
      end
      return link
    end,
  })
end
