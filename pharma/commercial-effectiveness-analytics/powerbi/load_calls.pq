// Power Query (M): load the gzipped CRM call log from GitHub
let
    Url = "https://raw.githubusercontent.com/mohammedelsayed741996-blip/berlin-data-portfolio/main/pharma/commercial-effectiveness-analytics/data/raw/crm_calls.csv.gz",
    Raw = Binary.Decompress(Web.Contents(Url), Compression.GZip),
    Csv = Csv.Document(Raw, [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Promoted = Table.PromoteHeaders(Csv, [PromoteAllScalars = true]),
    Typed = Table.TransformColumnTypes(Promoted, {{"day", type date}, {"duration_min", Int64.Type}}, "en-US"),
    AddMonth = Table.AddColumn(Typed, "month", each Date.StartOfMonth([day]), type date)
in
    AddMonth
