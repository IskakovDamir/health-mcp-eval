-- Pandoc filter for paper/report.pdf, run by paper/build.py after citeproc. Adapted from the manuscript build of
-- central-asia-yll (paper/filter.lua there).
--
-- 1. Authors given as {name, affiliation} in the front matter print the affiliation under the name on the title
--    page, and the PDF's author field holds the names only.
-- 2. An image path is read as GitHub reads it beside paper/report.md (../figures/fig1.png), or else from the
--    repository root (figures/fig1.png). The LaTeX gets the path from the root, where pandoc runs and where
--    tectonic looks for files (-Z search-path), and a missing figure stops the build here.
-- 3. Every image without a width of its own fills the text width.
-- 4. En and em dashes become hyphens. The writing rules of the repository exclude them, and citeproc writes an en
--    dash into page ranges of the reference list, where paper/build.py cannot see it.
-- 5. If the text has no heading of level 1 (its sections start at ##, as in RESULTS.md), every heading moves up by
--    the same number of levels, so that the highest one becomes a section of the article.
-- 6. Tables get column widths from their cells (pandoc would give every column of a wide pipe table the same width):
--    each column first gets room for its longest word and one character more, since capitals and bold type are wider
--    than the mean character, and the room left goes to the columns with long cells, by the mean of their longest and
--    their average cell (so a column of long row labels gets more than a column with one long cell). A table that does
--    not fit that way is set one size smaller (paper/header.tex defines \papertablefont). A table does not start in
--    the last lines of a page.

local root = pandoc.system.get_working_directory()

local function exists(path)
  local handle = io.open(path, "rb")
  if handle then
    handle:close()
    return true
  end
  return false
end

local function resolve(src)
  if src:sub(1, 1) == "/" then
    return src
  end
  local candidates
  if src:sub(1, 3) == "../" then
    candidates = { src:sub(4) }
  else
    candidates = { pandoc.path.join({ "paper", src }), src }
  end
  for _, path in ipairs(candidates) do
    if exists(pandoc.path.join({ root, path })) then
      return path
    end
  end
  error("paper/filter.lua: image not found: " .. src)
end

local DASHES = { "\u{2012}", "\u{2013}", "\u{2014}", "\u{2015}" }

local function undash(text)
  for _, dash in ipairs(DASHES) do
    text = text:gsub(dash, "-")
  end
  return text
end

-- Rough widths for the table rule of item 6, in points: the text width of A4 with 2.5 cm margins, \tabcolsep in
-- tables (paper/header.tex; pandoc leaves two of them between columns) and the mean width of a character in the two
-- table fonts.
local TEXT_WIDTH, TABCOLSEP = 453, 4
local CHAR_WIDTH = { footnotesize = 4.4, scriptsize = 3.7 }
local LONG_CELL = 30 -- a cell longer than this many characters wraps in any case, so it asks for no more room

local function measure(tbl)
  local words, cells, sums, counts = {}, {}, {}, {}
  for i = 1, #tbl.colspecs do
    words[i], cells[i], sums[i], counts[i] = 1, 1, 0, 0
  end
  local function visit(rows)
    for _, row in ipairs(rows) do
      local col = 1
      for _, cell in ipairs(row.cells) do
        if cell.col_span == 1 and col <= #tbl.colspecs then
          local text = pandoc.utils.stringify(cell.contents)
          local length = utf8.len(text) or #text
          cells[col] = math.max(cells[col], length)
          if length > 0 then
            sums[col], counts[col] = sums[col] + math.min(length, LONG_CELL), counts[col] + 1
          end
          for word in text:gmatch("%S+") do
            words[col] = math.max(words[col], (utf8.len(word) or #word) + 1)
          end
        end
        col = col + cell.col_span
      end
    end
  end
  visit(tbl.head.rows)
  for _, body in ipairs(tbl.bodies) do
    visit(body.head)
    visit(body.body)
  end
  visit(tbl.foot.rows)
  for i = 1, #tbl.colspecs do -- the room a column asks for: the mean of its longest and its average cell
    local mean = counts[i] > 0 and sums[i] / counts[i] or 1
    cells[i] = (math.min(cells[i], LONG_CELL) + mean) / 2
  end
  return words, cells
end

local function widths(words, cells, room)
  local least, wish = 0, 0
  for i = 1, #words do
    least = least + words[i]
    wish = wish + math.max(words[i], math.min(cells[i], LONG_CELL)) - words[i]
  end
  local share = (wish > 0 and room > least) and math.min(1, (room - least) / wish) or 0
  local result, total = {}, 0
  for i = 1, #words do
    result[i] = words[i] + share * (math.max(words[i], math.min(cells[i], LONG_CELL)) - words[i])
    total = total + result[i]
  end
  for i = 1, #words do
    result[i] = result[i] / total
  end
  return result, least <= room
end

local LABELS = 0.25 -- the least share of the width for a column of row labels (a table whose first header is empty)

-- The lines a table takes in its own font, roughly: each row as high as its longest cell needs at the column widths.
local function lines(tbl, fractions, room)
  local count = 0
  local function visit(rows)
    for _, row in ipairs(rows) do
      local tallest, col = 1, 1
      for _, cell in ipairs(row.cells) do
        if col <= #fractions then
          local text = pandoc.utils.stringify(cell.contents)
          local chars = math.max(1, fractions[col] * room)
          tallest = math.max(tallest, math.ceil((utf8.len(text) or #text) / chars))
        end
        col = col + cell.col_span
      end
      count = count + tallest
    end
  end
  visit(tbl.head.rows)
  for _, body in ipairs(tbl.bodies) do
    visit(body.body)
  end
  local caption = pandoc.utils.stringify(tbl.caption.long or {})
  return count + math.ceil((utf8.len(caption) or #caption) / 95) + 3
end

local function set_table(tbl)
  local words, cells = measure(tbl)
  local free = TEXT_WIDTH - 2 * TABCOLSEP * (#tbl.colspecs - 1)
  local font = "footnotesize"
  local fractions, fits = widths(words, cells, free / CHAR_WIDTH.footnotesize)
  if not fits then
    font = "scriptsize"
    fractions = widths(words, cells, free / CHAR_WIDTH.scriptsize)
  end
  local first = tbl.head.rows[1] and tbl.head.rows[1].cells[1]
  if first and pandoc.utils.stringify(first.contents) == "" and fractions[1] < LABELS then
    local rest = 1 - fractions[1]
    for i = 2, #fractions do
      fractions[i] = fractions[i] * (1 - LABELS) / rest
    end
    fractions[1] = LABELS
  end
  for i, spec in ipairs(tbl.colspecs) do
    tbl.colspecs[i] = { spec[1], fractions[i] }
  end
  return font, lines(tbl, fractions, free / CHAR_WIDTH[font])
end

-- The height of a line of table type in lines of the text: tables are set in \footnotesize with single spacing, the
-- text in 11pt with a spacing of 1.15 (paper/header.tex).
local TABLE_LINE = 0.7

-- Sets every table of a list of blocks, and keeps the table and the heading right above it off the last lines of a
-- page: a table that fits on a page starts on a new one unless the room left holds it, and a longer one needs ten
-- lines to start.
local function set_tables(blocks)
  local result = pandoc.Blocks({})
  for _, block in ipairs(blocks) do
    if block.t == "Table" then
      local font, height = set_table(block)
      local wanted = math.ceil(height * TABLE_LINE) + 2
      local room = wanted <= 32 and wanted or 10
      local need = pandoc.RawBlock("latex", "\\Needspace{" .. math.max(10, room) .. "\\baselineskip}")
      if #result > 0 and result[#result].t == "Header" then
        result:insert(#result, need)
      else
        result:insert(need)
      end
      result:insert(pandoc.RawBlock("latex", "\\renewcommand{\\papertablefont}{\\" .. font .. "}"))
      result:insert(block)
      result:insert(pandoc.RawBlock("latex", "\\renewcommand{\\papertablefont}{\\footnotesize}"))
    else
      result:insert(block)
    end
  end
  return result
end

local function author_entry(author)
  if pandoc.utils.type(author) ~= "table" or author.name == nil then
    return author, pandoc.utils.stringify(author)
  end
  local name = pandoc.Inlines(author.name)
  local entry = pandoc.Inlines(name)
  if author.affiliation ~= nil then
    entry:insert(pandoc.LineBreak())
    entry:insert(pandoc.RawInline("latex", "{\\small "))
    entry:extend(pandoc.Inlines(author.affiliation))
    entry:insert(pandoc.RawInline("latex", "}"))
  end
  return entry, pandoc.utils.stringify(name)
end

return {
  {
    Meta = function(meta)
      if meta.author == nil then
        return nil
      end
      local authors = pandoc.utils.type(meta.author) == "List" and meta.author or { meta.author }
      local entries, names = pandoc.List(), {}
      for _, author in ipairs(authors) do
        local entry, name = author_entry(author)
        entries:insert(entry)
        table.insert(names, name)
      end
      meta.author = entries
      meta["author-meta"] = table.concat(names, ", ")
      return meta
    end,
  },
  {
    Image = function(image)
      image.src = resolve(image.src)
      if image.attributes.width == nil then
        image.attributes.width = "100%"
      end
      return image
    end,
    Str = function(str)
      str.text = undash(str.text)
      return str
    end,
    Blocks = set_tables,
  },
  {
    Pandoc = function(doc)
      local top = math.huge
      doc.blocks:walk({
        Header = function(header)
          top = math.min(top, header.level)
        end,
      })
      if top == math.huge or top == 1 then
        return nil
      end
      doc.blocks = doc.blocks:walk({
        Header = function(header)
          header.level = header.level - (top - 1)
          return header
        end,
      })
      return doc
    end,
  },
}
