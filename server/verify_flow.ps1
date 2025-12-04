$baseUrl = "http://localhost:4000/api"

# 1. Parse Request
$parseBody = @{
    text = "Book a table for 2 tomorrow at 7 pm in Indore"
    currentSlot = "general"
} | ConvertTo-Json

Write-Host "Testing /api/parse..."
try {
    $parseResponse = Invoke-RestMethod -Method Post -Uri "$baseUrl/parse" -Body $parseBody -ContentType "application/json"
    Write-Host "Parse Response:"
    $parseResponse.parsed | Format-List
} catch {
    Write-Error "Parse Request Failed: $_"
    exit 1
}

# 2. AI Request (Confirmation)
$aiBody = @{
    messages = @(
        @{ role = "system"; content = "You are a helpful assistant." },
        @{ role = "user"; content = "Confirm booking for Siddharth, 2 people, tomorrow at 7 PM in Indore." }
    )
} | ConvertTo-Json

Write-Host "`nTesting /api/ai..."
try {
    $aiResponse = Invoke-RestMethod -Method Post -Uri "$baseUrl/ai" -Body $aiBody -ContentType "application/json"
    Write-Host "AI Response: $($aiResponse.reply)"
} catch {
    Write-Error "AI Request Failed: $_"
    exit 1
}
