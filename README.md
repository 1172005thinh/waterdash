# WATER QUALITY INDEX DASHBOARD

This is a private cloud-service dashboard to monitor/predict/impute water quality index (WQI) reports in local areas. The dashboard is designed as a web application that allows users to visualize WQI data, track trends, and make future predictions based on historical data. The application is built using modern web technologies and provides an intuitive interface for users to interact with the data.

## Scope of the Project

This project aims for a university course assignment rather than a full-fledged commercial product. The main objectives are to demonstrate the ability to build a self-hosted SaaS web application, implement data visualization techniques, and apply ML models for prediction and imputation of water quality index data.

- Dataset: A static dataset of WQI reports in China is provided for demonstration purposes. The dataset includes various water quality parameters and other information about the water sources/data collection points.
- Database: The application uses a local database `SQLite` to store the WQI data. The database is pre-populated with the provided dataset and can be updated with new data as needed.
- Web application: Static web pages with interactive visualizations are served to users. Recommending `nginx` as the web server, `javascript` for front-end interactivity, and `java` for back-end processing.
- ML models for prediction and imputation: The application includes local LLM models wrapped in a guardrail/tools-suite to provide predictions and imputation of missing WQI data.
- Self-hosted Deployment: The dashboard is deployed on a private self-built cloud server `hungthinhcloud`. All datasets are stored in a local database, web application is also hosted on the same server. Docker is used to containerize the application. Proxy and firewall configurations are set up to ensure secure access to the dashboard. Public access is available via static WAN and domain name. Suggested domain name `waterdash.hungthinhcloud.freeddns.org`.

## Who gonna use it?

University students and professors for educational purposes. Temporary access before service shutdown at the end of the course.

## Features

The features of this dashboard is designed based on UI/UX principles to provide a user-friendly experience. The main features include:

- **Dashboard Overview**: Provides a summary of the WQI data of a selected area, including key metrics, visualizations, trends and predictions (powered by ML models).
- **Detail View**: Allows users to inspect all the WQI detail data of a selected area, including historical data, missing values, and imputed values. Provide interactive tabular and graphical visualizations for better understanding.
- **Configuration**: Allows users to configure dashboard settings, including selecting themes (light/dark/auto), notifications and other visualizations settings.

## Git Repository

The source code for this project is under `MIT License` and is available on GitHub. The repository `
