function Pandoc(document)
  local fields = document.meta["report-fields"]
  local labels = document.meta["report-labels"]
  if fields == nil or labels == nil or #fields == 0 then
    error("report metadata must define fields and labels")
  end

  local inlines = pandoc.List()
  for index, field in ipairs(fields) do
    local key = pandoc.utils.stringify(field)
    if labels[key] == nil then
      error("missing report label: " .. key)
    end
    local label = pandoc.utils.stringify(labels[key])
    if label == "" or label:find("[%s%c]") then
      error("report labels must be nonempty words")
    end
    if index > 1 then
      inlines:insert(pandoc.Space())
    end
    inlines:insert(pandoc.Str(label))
  end

  document.blocks = {pandoc.Para(inlines)}
  return document
end
