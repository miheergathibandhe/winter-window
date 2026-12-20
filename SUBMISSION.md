# Winter Hacks Submission Draft

**Status:** The public repository is available at https://github.com/miheergathibandhe/winter-window. The hackathon entry and demo video are not submitted. No AWS cloud services are deployed from this workspace.

## Problem

Winter fog and elevated PM2.5 can make commute conditions vary by city and hour. Winter Window helps commuters compare forecast-based travel windows for a city or inter-city corridor.

## What We Built

The React and Vite frontend uses a Python API to combine Open-Meteo visibility, weather, and modeled PM2.5 forecasts. It ranks a two-hour commute window and supports route comparison, an India city board, and alert flows. When a fresh nearby OpenAQ station reading and API key are available, the backend can use that reading to calibrate the PM2.5 forecast. Scores are heuristic and are not an accuracy or safety guarantee.

## AWS

`infra/template.yaml` defines an AWS SAM deployment using API Gateway, Lambda, DynamoDB, EventBridge, and SNS. Winter Hacks accepts AWS open-source tools as well as AWS cloud services; its brief lists SAM CLI as a local option that does not require an AWS account. We used SAM CLI to validate the template and build the Lambda package. The current app run uses an in-memory cache and simulated alerts; no AWS cloud resources are deployed. The demo must show the product and actual SAM CLI use without claiming the cloud services are live.

## AI Assistance

GitHub Copilot assisted with code and documentation work. Confirm whether any other team members used additional AI tools and disclose them here before submitting.

## Remaining Submission Item

Record and submit the required demo video (under three minutes) showing the product, its audience, and SAM CLI use.
