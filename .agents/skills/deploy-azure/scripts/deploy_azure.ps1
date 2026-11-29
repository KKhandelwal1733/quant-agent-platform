$ErrorActionPreference = "Stop"
$env:PYTHONIOENCODING = "utf-8"

$RootDir = (Resolve-Path (Join-Path $PSScriptRoot "..\..\..\..")).Path
Push-Location $RootDir

try {
    # Load .env.local
    if (Test-Path ".env.local") {
        Get-Content ".env.local" | ForEach-Object {
            $line = $_.Trim()
            if ($line -and -not $line.StartsWith("#") -and $line.Contains("=")) {
                $parts = $line.Split("=", 2)
                [Environment]::SetEnvironmentVariable($parts[0].Trim(), $parts[1].Trim(), "Process")
            }
        }
    }

    $DatabaseUrl = $env:DATABASE_URL
    $GeminiApiKey = $env:GEMINI_API_KEY
    if (-not $DatabaseUrl) { throw "DATABASE_URL must be set" }
    if (-not $GeminiApiKey) { throw "GEMINI_API_KEY must be set" }

    $HitlSecret = if ($env:HITL_SIGNING_SECRET) { $env:HITL_SIGNING_SECRET } elseif ($env:HITL_HMAC_SECRET) { $env:HITL_HMAC_SECRET } else { -join ((1..64) | ForEach-Object { "{0:x}" -f (Get-Random -Maximum 16) }) }
    $SchedulerToken = if ($env:SCHEDULER_AUTH_TOKEN) { $env:SCHEDULER_AUTH_TOKEN } elseif ($env:API_TRIGGER_TOKEN) { $env:API_TRIGGER_TOKEN } else { -join ((1..64) | ForEach-Object { "{0:x}" -f (Get-Random -Maximum 16) }) }

    $Az = if (Get-Command az -ErrorAction SilentlyContinue) { "az" } else { "C:\Program Files\Microsoft SDKs\Azure\CLI2\wbin\az.cmd" }
    $Swa = if (Get-Command swa -ErrorAction SilentlyContinue) { "swa" } else { Join-Path $env:APPDATA "npm\swa.cmd" }

    $Region = if ($env:AZURE_REGION) { $env:AZURE_REGION } else { "centralindia" }
    $Rg = if ($env:AZURE_RESOURCE_GROUP) { $env:AZURE_RESOURCE_GROUP } else { "rg-quant-agent-in" }
    $SubId = (& $Az account show --query id -o tsv).Trim()
    $Suffix = ($SubId -replace "-", "").Substring(0, 8)
    $AcrName = if ($env:ACR_NAME) { $env:ACR_NAME } else { "acrquant$Suffix" }
    $EnvName = if ($env:ACA_ENV_NAME) { $env:ACA_ENV_NAME } else { "cae-quant-agent" }
    $AppName = if ($env:ACA_APP_NAME) { $env:ACA_APP_NAME } else { "ca-quant-api" }
    $JobName = if ($env:ACA_JOB_NAME) { $env:ACA_JOB_NAME } else { "job-quant-daily-audit" }
    $SwaName = if ($env:SWA_NAME) { $env:SWA_NAME } else { "swa-quant-$Suffix" }
    $SwaLocation = if ($env:SWA_LOCATION) { $env:SWA_LOCATION } else { "eastasia" }
    $ImageTag = if ($env:IMAGE_TAG) { $env:IMAGE_TAG } else { Get-Date -Format "yyyyMMddHHmmss" }
    $ImageUri = "$AcrName.azurecr.io/quant-api:$ImageTag"

    function Test-AzExists {
        param([scriptblock]$Cmd)
        $prev = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        try {
            & $Cmd *> $null
            return ($LASTEXITCODE -eq 0)
        } finally {
            $ErrorActionPreference = $prev
        }
    }

    Write-Host "[0/7] Checking containerapp CLI extension..."
    if (-not (Test-AzExists { & $Az extension show --name containerapp --output none })) {
        & $Az extension add --name containerapp --yes --only-show-errors | Out-Null
    }

    Write-Host "[1/7] Registering Azure providers..."
    foreach ($ns in @("Microsoft.App", "Microsoft.ContainerRegistry", "Microsoft.Web", "Microsoft.OperationalInsights")) {
        & $Az provider register --namespace $ns --wait | Out-Null
    }

    Write-Host "[2/7] Creating Resource Group ($Rg in $Region)..."
    & $Az group create --name $Rg --location $Region --output none

    Write-Host "[3/7] Creating ACR ($AcrName) and ensuring image ($ImageUri)..."
    if (-not (Test-AzExists { & $Az acr show --name $AcrName --resource-group $Rg --output none })) {
        & $Az acr create --resource-group $Rg --name $AcrName --sku Basic --location $Region --admin-enabled true --output none
    } else {
        & $Az acr update --resource-group $Rg --name $AcrName --admin-enabled true --output none
    }
    if (-not $env:IMAGE_TAG) {
        [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
        & $Az acr build --registry $AcrName --image "quant-api:$ImageTag" --file "apps/api/Dockerfile" .
    }
    $AcrUser = (& $Az acr credential show --name $AcrName --resource-group $Rg --query username -o tsv).Trim()
    $AcrPass = (& $Az acr credential show --name $AcrName --resource-group $Rg --query "passwords[0].value" -o tsv).Trim()

    Write-Host "[4/7] Creating Container Apps Environment ($EnvName)..."
    if (-not (Test-AzExists { & $Az containerapp env show --name $EnvName --resource-group $Rg --output none })) {
        & $Az containerapp env create --name $EnvName --resource-group $Rg --location $Region --output none
    }

    Write-Host "[5/7] Deploying Container App ($AppName)..."
    if (-not (Test-AzExists { & $Az containerapp show --name $AppName --resource-group $Rg --output none })) {
        & $Az containerapp create `
            --name $AppName `
            --resource-group $Rg `
            --environment $EnvName `
            --image $ImageUri `
            --registry-server "$AcrName.azurecr.io" `
            --registry-username $AcrUser `
            --registry-password $AcrPass `
            --ingress external `
            --target-port 8000 `
            --min-replicas 0 `
            --max-replicas 1 `
            --cpu 0.5 `
            --memory 1.0Gi `
            --secrets "gemini-api-key=$GeminiApiKey" "database-url=$DatabaseUrl" "hitl-signing-secret=$HitlSecret" "scheduler-auth-token=$SchedulerToken" `
            --env-vars "GEMINI_API_KEY=secretref:gemini-api-key" "DATABASE_URL=secretref:database-url" "HITL_SIGNING_SECRET=secretref:hitl-signing-secret" "SCHEDULER_AUTH_TOKEN=secretref:scheduler-auth-token" "AZURE_SUBSCRIPTION_ID=$SubId" "AZURE_RESOURCE_GROUP=$Rg" "AZURE_SCHEDULER_JOB_NAME=$JobName" `
            --output none
    } else {
        & $Az containerapp registry set --name $AppName --resource-group $Rg --server "$AcrName.azurecr.io" --username $AcrUser --password $AcrPass --output none
        & $Az containerapp secret set --name $AppName --resource-group $Rg --secrets "gemini-api-key=$GeminiApiKey" "database-url=$DatabaseUrl" "hitl-signing-secret=$HitlSecret" "scheduler-auth-token=$SchedulerToken" --output none
        & $Az containerapp update --name $AppName --resource-group $Rg --image $ImageUri --min-replicas 0 --max-replicas 1 --output none
    }

    $ContainerAppFqdn = (& $Az containerapp show --name $AppName --resource-group $Rg --query properties.configuration.ingress.fqdn -o tsv).Trim()
    $ContainerAppUrl = "https://$ContainerAppFqdn"

    Write-Host "[6/7] Creating ACA Scheduled Job (${JobName}: 35 10 * * 1-5 UTC)..."
    if (-not (Test-AzExists { & $Az containerapp job show --name $JobName --resource-group $Rg --output none })) {
        & $Az containerapp job create `
            --name $JobName `
            --resource-group $Rg `
            --environment $EnvName `
            --trigger-type Schedule `
            --cron-expression "35 10 * * 1-5" `
            --replica-timeout 600 `
            --replica-retry-limit 1 `
            --parallelism 1 `
            --replica-completion-count 1 `
            --image $ImageUri `
            --registry-server "$AcrName.azurecr.io" `
            --registry-username $AcrUser `
            --registry-password $AcrPass `
            --cpu 0.5 `
            --memory 1.0Gi `
            --command "python" `
            --args "scripts/run_scheduled_audit.py" `
            --secrets "gemini-api-key=$GeminiApiKey" "database-url=$DatabaseUrl" "hitl-signing-secret=$HitlSecret" `
            --env-vars "GEMINI_API_KEY=secretref:gemini-api-key" "DATABASE_URL=secretref:database-url" "HITL_SIGNING_SECRET=secretref:hitl-signing-secret" `
            --output none
    } else {
        & $Az containerapp job update --name $JobName --resource-group $Rg --image $ImageUri --output none
    }

    Write-Host "[7/7] Building dashboard and deploying to Azure Static Web Apps ($SwaName)..."
    if (-not (Test-AzExists { & $Az staticwebapp show --name $SwaName --resource-group $Rg --output none })) {
        & $Az staticwebapp create --name $SwaName --resource-group $Rg --location $SwaLocation --sku Free --output none
    }

    Push-Location "apps/dashboard"
    $env:VITE_API_BASE_URL = $ContainerAppUrl
    npm run build
    Pop-Location

    $SwaToken = (& $Az staticwebapp secrets list --name $SwaName --resource-group $Rg --query properties.apiKey -o tsv).Trim()
    & $Swa deploy "apps/dashboard/dist" --deployment-token $SwaToken --env production

    $SwaHost = (& $Az staticwebapp show --name $SwaName --resource-group $Rg --query defaultHostname -o tsv).Trim()
    Write-Host "Deployment complete!"
    Write-Host "  Backend Container App: $ContainerAppUrl"
    Write-Host "  Frontend Static Web App: https://$SwaHost"
    Write-Host "  Scheduled Job: $JobName (35 10 * * 1-5 UTC / 4:05 PM IST Mon-Fri)"
} finally {
    Pop-Location
}
