# Changelog

Every milestone merged into `main` gets a version. Until 1.0.0, each milestone raises the middle
number and fixes in between raise the last.

## 0.7.0 - Search and tags

- Search the cookbook by title, description, author, source site, ingredients and tags, ignoring
  case and accents
- Tag recipes, and filter the cookbook by one or more tags
- Mealie tags and categories are imported as tags, and added to recipes imported earlier without
  any

## 0.6.0 - Photos

- One photo per recipe, shown in a 4:3 frame on the cookbook cards and the recipe page
- Choose, replace or remove a photo in the editor
- The photo is saved with a recipe imported from a link
- Photos are imported from Mealie backups, and added to recipes imported earlier without one

## 0.5.0 - Import

- Import a recipe from a link, with a review screen before anything is saved
- Import a whole cookbook from a Mealie backup; importing the same backup again creates no copies

## 0.4.0 - Recipe screens

- Web app: browse the cookbook, read a recipe, and write, edit and delete recipes

## 0.3.0 - Accounts

- Household accounts: each person signs in with their own name and password
- Browsers stay signed in with a cookie; apps use a token

## 0.2.0 - Recipe store

- Recipes with ingredients, steps, sections, times, yield and source, kept in a SQLite database
  in `/data`
- REST API under `/api/v1`

## 0.1.0 - Foundation

- One container serving the API and the web app
- Images built on GitHub and published to `ghcr.io/pusta/tavola_recipes`
