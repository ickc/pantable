-- Run the pantable filter, as installed, from the site's build.
--
-- The pages list this Lua filter, which hands the document to the pantable
-- executable (para runs pantable itself in its place: docs/parasite.toml). pandoc runs it from the page's directory, so an
-- `include` in a table is relative to the page.
function Pandoc(doc)
  return pandoc.utils.run_json_filter(doc, "pantable", { FORMAT })
end
