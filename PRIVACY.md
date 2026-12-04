# Curious Minds Puzzles Publisher: privacy policy

**Last updated:** 4 December 2026 · **Contact:** curiousmindpuzzle@gmail.com

The Curious Minds Puzzles Publisher ("the API Client") is a private automation used only by the owner of the Curious Minds Puzzles YouTube channel to upload the channel's own videos. It has no other users.

## YouTube API Services

- **This API Client uses YouTube API Services.**
- By using it you agree to be bound by the **YouTube Terms of Service**: https://www.youtube.com/t/terms
- Google's handling of data is described in the **Google Privacy Policy**: http://www.google.com/policies/privacy

## What it accesses, and why

- With the channel owner's OAuth permission it calls the YouTube Data API to upload videos (videos.insert), set their titles, descriptions and publish times, and add them to the channel's playlists (playlistItems.insert, playlists.list).
- It acts **on the Curious Minds Puzzles channel only**. It does not access, collect, store or display data about any other YouTube user or viewer.

## What it stores, and for how long

- One OAuth refresh token for the channel, kept as an encrypted GitHub Actions secret. It is used only to upload the channel's own videos and is kept until access is revoked.
- Video IDs of the channel's own uploads, kept in the project's puzzle tracker for scheduling.
- No personal data about viewers is collected, stored, sold or shared. No cookies are placed and no device information is collected.

## Sharing

- Videos and their text are sent to YouTube (Google) for publishing.
- Finished videos are posted to the channel's own Instagram and Facebook accounts through Make.com. No YouTube API data is shared with them.

## Revoking access and deleting data

- Access can be revoked at any time through the Google security settings page: https://security.google.com/settings/security/permissions
- On revocation, or on request to curiousmindpuzzle@gmail.com, the stored token and any stored API data are deleted within 7 days.
