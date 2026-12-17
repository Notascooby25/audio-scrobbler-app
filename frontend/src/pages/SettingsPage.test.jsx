import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import SettingsPage from "./SettingsPage";
import { SkinProvider } from "../skins/useSkin";
import {
  advancedDeleteImports,
  enableLikedTracksSync,
  fetchBlocks,
  fetchImportBatches,
  fetchScrobbleSettings,
  fetchUserSettings,
  removeBlock,
  submitUnifiedImport,
  updateScrobbleSettings,
  updateUserSettings,
  downloadScrobblesExport,
  generateJukeboxShortcutToken,
  revokeJukeboxShortcutToken,
} from "../api";

vi.mock("../api", () => ({
  API_BASE_URL: "/api",
  fetchUserSettings: vi.fn(),
  updateUserSettings: vi.fn(),
  fetchScrobbleSettings: vi.fn(),
  updateScrobbleSettings: vi.fn(),
  enableLikedTracksSync: vi.fn(),
  fetchBlocks: vi.fn(),
  removeBlock: vi.fn(),
  deleteImportedScrobbles: vi.fn(),
  fetchImportBatches: vi.fn(),
  advancedDeleteImports: vi.fn(),
  startArtworkBackfill: vi.fn(),
  submitUnifiedImport: vi.fn(),
  downloadScrobblesExport: vi.fn(),
  generateJukeboxShortcutToken: vi.fn(),
  revokeJukeboxShortcutToken: vi.fn(),
}));

const settings = {
  user_id: 1,
  default_date_range: "last.week",
  theme: "system",
  default_page_size: 50,
  default_library_view: "list",
  scrobbles_view: null,
  artists_view: null,
  albums_view: null,
  tracks_view: null,
  show_artwork: true,
  show_source_badges: true,
  timestamp_mode: "relative",
  accent_color: "blue_monday",
  scrobbles_page_size: null,
  artists_page_size: null,
  albums_page_size: null,
  tracks_page_size: null,
};

const scrobbleSettings = {
  user_id: 1,
  strip_remaster_tags: true,
  poll_interval_minutes: 5,
  liked_tracks_sync_enabled: false,
  liked_tracks_backfill_in_progress: false,
  liked_tracks_last_synced_at: null,
};

describe("SettingsPage", () => {
  beforeEach(() => {
    localStorage.setItem(
      "audio-scrobbler-session",
      JSON.stringify({ accessToken: "token", userId: 1 })
    );
    fetchUserSettings.mockResolvedValue(settings);
    fetchBlocks.mockResolvedValue({ blocks: [] });
    fetchImportBatches.mockResolvedValue({ batches: [] });
    updateUserSettings.mockImplementation(({ changes }) =>
      Promise.resolve({ ...settings, ...changes })
    );
    fetchScrobbleSettings.mockResolvedValue(scrobbleSettings);
    updateScrobbleSettings.mockImplementation(({ changes }) =>
      Promise.resolve({ ...scrobbleSettings, ...changes })
    );
    enableLikedTracksSync.mockResolvedValue({
      ...scrobbleSettings,
      liked_tracks_sync_enabled: true,
      liked_tracks_backfill_in_progress: true,
    });
  });

  afterEach(() => {
    cleanup();
    localStorage.clear();
    vi.clearAllMocks();
  });

  it("loads the Last 7 days default and automatically saves changes", async () => {
    render(
      <MemoryRouter>
        <SettingsPage />
      </MemoryRouter>
    );

    await waitFor(() =>
      expect(screen.getByLabelText("Default date range")).toHaveValue("last.week")
    );
    fireEvent.change(screen.getByLabelText("Default date range"), {
      target: { value: "last.month" },
    });

    await waitFor(
      () =>
        expect(updateUserSettings).toHaveBeenCalledWith({
          token: "token",
          changes: { default_date_range: "last.month" },
        }),
      { timeout: 1000 }
    );
  });

  it("updates the theme setting and saves it", async () => {
    fetchUserSettings.mockResolvedValue(settings);
    updateUserSettings.mockResolvedValue({ ...settings, theme: "dark" });
    render(
      <MemoryRouter>
        <SettingsPage />
      </MemoryRouter>
    );

    await waitFor(() => expect(screen.getByLabelText("Theme")).toHaveValue("system"));
    fireEvent.change(screen.getByLabelText("Theme"), { target: { value: "dark" } });

    await waitFor(
      () =>
        expect(updateUserSettings).toHaveBeenCalledWith({
          token: "token",
          changes: { theme: "dark" },
        }),
      { timeout: 1000 }
    );
    expect(localStorage.getItem("audio-scrobbler-theme")).toBe("dark");
    expect(document.documentElement.getAttribute("data-theme")).toBe("dark");
  });

  it("renders 8 song-title accent colour options in a dropdown and updates the setting on selection", async () => {
    fetchUserSettings.mockResolvedValue(settings);
    updateUserSettings.mockResolvedValue({ ...settings, accent_color: "purple_rain" });
    render(
      <MemoryRouter>
        <SettingsPage />
      </MemoryRouter>
    );

    // Verify swatch radiogroup is rendered with current value and options
    await waitFor(() =>
      expect(screen.getByRole("radio", { name: "Blue Monday" })).toHaveAttribute(
        "aria-checked",
        "true"
      )
    );
    const radios = screen
      .getByRole("radiogroup", { name: "Accent colour" })
      .querySelectorAll('[role="radio"]');
    expect(radios).toHaveLength(8);
    expect(screen.getByRole("radio", { name: "Green Eyes" })).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Red Red Wine" })).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Purple Rain" })).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Fool's Gold" })).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Paint It Black" })).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Pretty in Pink" })).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Orange Crush" })).toBeInTheDocument();

    // Select Purple Rain
    fireEvent.click(screen.getByRole("radio", { name: "Purple Rain" }));

    await waitFor(
      () =>
        expect(updateUserSettings).toHaveBeenCalledWith({
          token: "token",
          changes: { accent_color: "purple_rain" },
        }),
      { timeout: 1000 }
    );
    expect(localStorage.getItem("audio-scrobbler-accent")).toBe("purple_rain");
    expect(document.documentElement.getAttribute("data-accent")).toBe("purple_rain");
  });

  it("lists blocked items in Data tab and unblocks them individually", async () => {
    fetchBlocks.mockResolvedValue({
      blocks: [
        { id: 7, entity_type: "album", name: "Football Weekly", created_at: "2026-09-11T10:00:00" },
      ],
    });
    removeBlock.mockResolvedValue();

    render(
      <MemoryRouter>
        <SettingsPage />
      </MemoryRouter>
    );

    // Switch to Data tab
    fireEvent.click(screen.getByRole("tab", { name: "Data" }));

    // Expand Blocked items accordion
    await waitFor(() =>
      expect(screen.getByRole("button", { name: /Blocked items \(1\)/i })).toBeInTheDocument()
    );
    fireEvent.click(screen.getByRole("button", { name: /Blocked items \(1\)/i }));

    await waitFor(() => expect(screen.getByText("Football Weekly")).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: "Unblock" }));

    // Confirm dialog
    const confirmBtn = screen.getByRole("button", { name: /^Confirm Unblock$/i });
    fireEvent.click(confirmBtn);

    await waitFor(() => expect(screen.queryByText("Football Weekly")).not.toBeInTheDocument());
    expect(removeBlock).toHaveBeenCalledWith({ token: "token", blockId: 7 });
  });

  it("renders all 8 tabs with Danger Zone visually distinct and switches between them", async () => {
    render(
      <MemoryRouter>
        <SettingsPage />
      </MemoryRouter>
    );

    // All 8 tabs present
    const generalTab = await screen.findByRole("tab", { name: "General" });
    const viewsTab = screen.getByRole("tab", { name: "Views" });
    const scrobbleTab = screen.getByRole("tab", { name: "Scrobble" });
    const dataTab = screen.getByRole("tab", { name: "Data" });
    const notificationsTab = screen.getByRole("tab", { name: "Notifications" });
    const guideTab = screen.getByRole("tab", { name: "User Guide" });
    const faqTab = screen.getByRole("tab", { name: "FAQ" });
    const dangerTab = screen.getByRole("tab", { name: "Danger Zone" });

    expect(generalTab).toBeInTheDocument();
    expect(viewsTab).toBeInTheDocument();
    expect(scrobbleTab).toBeInTheDocument();
    expect(dataTab).toBeInTheDocument();
    expect(notificationsTab).toBeInTheDocument();
    expect(guideTab).toBeInTheDocument();
    expect(faqTab).toBeInTheDocument();
    expect(dangerTab).toBeInTheDocument();

    // Danger Zone tab has destructive styling class
    expect(dangerTab).toHaveClass("destructive");

    // Initially on General tab
    expect(generalTab).toHaveClass("active");
    expect(screen.getByLabelText("Default date range")).toBeInTheDocument();
    expect(screen.queryByLabelText("Artists view")).not.toBeInTheDocument();

    // Switch to User Guide tab
    fireEvent.click(guideTab);
    expect(guideTab).toHaveClass("active");
    expect(screen.getByRole("heading", { name: /user guide & manual/i })).toBeInTheDocument();
    expect(screen.queryByLabelText("Default date range")).not.toBeInTheDocument();

    // Switch to FAQ tab
    fireEvent.click(faqTab);
    expect(faqTab).toHaveClass("active");
    expect(
      screen.getByRole("heading", { name: /frequently asked questions/i })
    ).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: /user guide & manual/i })).not.toBeInTheDocument();

    // Switch to Views tab
    fireEvent.click(viewsTab);
    expect(viewsTab).toHaveClass("active");
    expect(screen.getByLabelText("Artists view")).toBeInTheDocument();
    expect(screen.getByLabelText("Scrobbles view")).toBeInTheDocument();
    expect(screen.queryByLabelText("Default date range")).not.toBeInTheDocument();

    // Switch to Data tab
    fireEvent.click(dataTab);
    expect(dataTab).toHaveClass("active");
    expect(screen.getByRole("button", { name: "Backfill Missing Artwork" })).toBeInTheDocument();

    // Switch to Danger Zone tab
    fireEvent.click(dangerTab);
    expect(dangerTab).toHaveClass("active");
    expect(
      screen.getByText(
        "Deleting scrobbles removes them permanently from your library. This cannot be undone."
      )
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Delete Scrobbles" })).toBeInTheDocument();
  });

  it("supports deep-linking to the User Guide tab via ?tab=guide", async () => {
    render(
      <MemoryRouter initialEntries={["/settings?tab=guide"]}>
        <SettingsPage />
      </MemoryRouter>
    );

    const guideTab = await screen.findByRole("tab", { name: "User Guide" });
    expect(guideTab).toHaveClass("active");
    expect(screen.getByRole("heading", { name: /user guide & manual/i })).toBeInTheDocument();
    expect(screen.queryByLabelText("Default date range")).not.toBeInTheDocument();
  });

  it("supports deep-linking to the FAQ tab via ?tab=faq", async () => {
    render(
      <MemoryRouter initialEntries={["/settings?tab=faq"]}>
        <SettingsPage />
      </MemoryRouter>
    );

    const faqTab = await screen.findByRole("tab", { name: "FAQ" });
    expect(faqTab).toHaveClass("active");
    expect(
      screen.getByRole("heading", { name: /frequently asked questions/i })
    ).toBeInTheDocument();
    expect(screen.queryByLabelText("Default date range")).not.toBeInTheDocument();
  });

  it("preserves form state when switching tabs", async () => {
    render(
      <MemoryRouter>
        <SettingsPage />
      </MemoryRouter>
    );

    // Switch to Danger Zone
    const dangerTab = await screen.findByRole("tab", { name: "Danger Zone" });
    fireEvent.click(dangerTab);

    // Select "By Date Range" mode and set dates
    fireEvent.click(screen.getByLabelText("By Date Range"));
    const startDateInput = screen.getByLabelText("Start Date:");
    fireEvent.change(startDateInput, { target: { value: "2025-01-01" } });
    expect(startDateInput).toHaveValue("2025-01-01");

    // Switch away to General tab
    const generalTab = screen.getByRole("tab", { name: "General" });
    fireEvent.click(generalTab);
    expect(screen.getByLabelText("Default date range")).toBeInTheDocument();

    // Switch back to Danger Zone tab
    fireEvent.click(dangerTab);
    // Selected mode and date inputs are preserved
    expect(screen.getByLabelText("By Date Range")).toBeChecked();
    expect(screen.getByLabelText("Start Date:")).toHaveValue("2025-01-01");
  });

  it("requires typed DELETE confirmation modal before deleting scrobbles", async () => {
    advancedDeleteImports.mockResolvedValue({ deleted: 32 });

    render(
      <MemoryRouter>
        <SettingsPage />
      </MemoryRouter>
    );

    // Click the Danger Zone tab
    const dangerTab = await screen.findByRole("tab", { name: "Danger Zone" });
    fireEvent.click(dangerTab);

    // Click the main Delete Scrobbles button in the Danger Zone
    const openDeleteBtn = await screen.findByRole("button", { name: "Delete Scrobbles" });
    fireEvent.click(openDeleteBtn);

    // Modal dialog should now be visible
    expect(await screen.findByRole("dialog")).toBeInTheDocument();
    expect(screen.getByText("Permanently Delete Scrobbles")).toBeInTheDocument();

    // Confirm button inside the dialog should be disabled
    const dialogConfirmBtn = screen.getAllByRole("button", { name: "Delete Scrobbles" })[1];
    expect(dialogConfirmBtn).toBeDisabled();

    // Typing DELETE enables it
    const input = screen.getByPlaceholderText("DELETE");
    fireEvent.change(input, { target: { value: "DELETE" } });
    expect(dialogConfirmBtn).not.toBeDisabled();

    // Submitting triggers the API call
    fireEvent.click(dialogConfirmBtn);

    await waitFor(() =>
      expect(advancedDeleteImports).toHaveBeenCalledWith({
        token: "token",
        source: "youtube",
        startDate: null,
        endDate: null,
        batchTime: null,
      })
    );

    // Success status message displayed
    await waitFor(() =>
      expect(screen.getByText("Deleted 32 scrobbles successfully.")).toBeInTheDocument()
    );
  });

  it("lets you pick the second batch when two sources share the same import hour, and deletes only that source", async () => {
    fetchImportBatches.mockResolvedValue({
      batches: [
        { batch_time: "2026-11-20T18:00:00", source: "spotify", count: 8 },
        { batch_time: "2026-11-20T18:00:00", source: "youtube", count: 35570 },
        { batch_time: "2026-11-20T17:00:00", source: "spotify", count: 18 },
      ],
    });
    advancedDeleteImports.mockResolvedValue({ deleted: 35570 });

    render(
      <MemoryRouter>
        <SettingsPage />
      </MemoryRouter>
    );

    fireEvent.click(await screen.findByRole("tab", { name: "Danger Zone" }));
    fireEvent.click(screen.getByLabelText("By Import Batch"));

    const select = await screen.findByLabelText(/Select Batch/);
    await waitFor(() => expect(select.options.length).toBe(4));
    const youtubeOption = Array.from(select.options).find((o) => /^youtube/.test(o.textContent));
    fireEvent.change(select, { target: { value: youtubeOption.value } });

    // The dropdown must show the YouTube row, not the Spotify row above it.
    expect(select.options[select.selectedIndex].textContent).toMatch(/^youtube - 35570/);

    fireEvent.click(screen.getByRole("button", { name: "Delete Scrobbles" }));
    expect(await screen.findByText(/\(35570 scrobbles\)/)).toBeInTheDocument();
    fireEvent.change(screen.getByPlaceholderText("DELETE"), { target: { value: "DELETE" } });
    fireEvent.click(screen.getAllByRole("button", { name: "Delete Scrobbles" })[1]);

    await waitFor(() =>
      expect(advancedDeleteImports).toHaveBeenCalledWith({
        token: "token",
        source: "youtube",
        startDate: null,
        endDate: null,
        batchTime: "2026-11-20T18:00:00",
      })
    );
  });

  it("saves the strip remaster tags toggle and poll interval from the Scrobble tab and displays Scope Creep", async () => {
    render(
      <MemoryRouter>
        <SettingsPage />
      </MemoryRouter>
    );

    const scrobbleTab = await screen.findByRole("tab", { name: "Scrobble" });
    fireEvent.click(scrobbleTab);

    expect(screen.getByText("BBC Sounds - Scope Creep")).toBeInTheDocument();

    const stripToggle = await screen.findByLabelText(/Strip remaster tags/);
    expect(stripToggle).toBeChecked();
    fireEvent.click(stripToggle);

    await waitFor(
      () =>
        expect(updateScrobbleSettings).toHaveBeenCalledWith({
          token: "token",
          changes: { strip_remaster_tags: false },
        }),
      { timeout: 1000 }
    );

    fireEvent.change(screen.getByLabelText("Poll frequency"), { target: { value: "30" } });

    await waitFor(
      () =>
        expect(updateScrobbleSettings).toHaveBeenCalledWith({
          token: "token",
          changes: { poll_interval_minutes: 30 },
        }),
      { timeout: 1000 }
    );
  });

  it("triggers liked-songs sync once and then shows it as active", async () => {
    render(
      <MemoryRouter>
        <SettingsPage />
      </MemoryRouter>
    );

    const dataTab = await screen.findByRole("tab", { name: "Data" });
    fireEvent.click(dataTab);

    const syncButton = await screen.findByRole("button", { name: "Sync Liked Songs" });
    fireEvent.click(syncButton);

    await waitFor(() => expect(enableLikedTracksSync).toHaveBeenCalledWith({ token: "token" }));
    await waitFor(() => expect(screen.getByText(/Liked songs sync is active/)).toBeInTheDocument());
    expect(screen.queryByRole("button", { name: "Sync Liked Songs" })).not.toBeInTheDocument();
  });

  it("triggers scrobble export download from the Data tab", async () => {
    downloadScrobblesExport.mockResolvedValue();
    render(
      <MemoryRouter>
        <SettingsPage />
      </MemoryRouter>
    );

    const dataTab = await screen.findByRole("tab", { name: "Data" });
    fireEvent.click(dataTab);

    expect(screen.getByText("Export Listening History")).toBeInTheDocument();
    const csvButton = screen.getByRole("button", { name: "Download CSV" });
    const jsonButton = screen.getByRole("button", { name: "Download JSON" });
    expect(csvButton).toBeInTheDocument();
    expect(jsonButton).toBeInTheDocument();

    fireEvent.click(csvButton);
    await waitFor(() =>
      expect(downloadScrobblesExport).toHaveBeenCalledWith({ token: "token", format: "csv" })
    );

    fireEvent.click(jsonButton);
    await waitFor(() =>
      expect(downloadScrobblesExport).toHaveBeenCalledWith({ token: "token", format: "json" })
    );
  });

  it("allows configuring default and category visible amounts in Views tab", async () => {
    render(
      <MemoryRouter>
        <SettingsPage />
      </MemoryRouter>
    );

    const viewsTab = await screen.findByRole("tab", { name: "Views" });
    fireEvent.click(viewsTab);

    expect(screen.getByLabelText("Default visible amount per page")).toBeInTheDocument();
    expect(screen.getByLabelText("Scrobbles per page")).toBeInTheDocument();
    expect(screen.getByLabelText("Artists per page")).toBeInTheDocument();
    expect(screen.getByLabelText("Albums per page")).toBeInTheDocument();
    expect(screen.getByLabelText("Tracks per page")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Artists per page"), {
      target: { value: "20" },
    });
    await waitFor(
      () =>
        expect(updateUserSettings).toHaveBeenCalledWith({
          token: "token",
          changes: { artists_page_size: 20 },
        }),
      { timeout: 1000 }
    );
  });

  it("shows skin switcher in Appearance when multiple live skins exist", async () => {
    render(
      <MemoryRouter initialEntries={["/settings"]}>
        <SkinProvider>
          <SettingsPage />
        </SkinProvider>
      </MemoryRouter>
    );

    await screen.findByRole("tabpanel", { name: "General" });
    expect(screen.getByLabelText("Skin")).toBeInTheDocument();
  });

  it("shows skin switcher in Appearance when ?skin=sleeve is present and allows toggling", async () => {
    render(
      <MemoryRouter initialEntries={["/settings?skin=sleeve"]}>
        <SkinProvider>
          <SettingsPage />
        </SkinProvider>
      </MemoryRouter>
    );

    const skinSelect = await screen.findByLabelText("Skin");
    expect(skinSelect).toBeInTheDocument();

    fireEvent.change(skinSelect, { target: { value: "sleeve" } });
    await waitFor(
      () =>
        expect(updateUserSettings).toHaveBeenCalledWith({
          token: "token",
          changes: { skin: "sleeve" },
        }),
      { timeout: 1000 }
    );
  });

  it("allows toggling the match album sleeve setting", async () => {
    render(
      <MemoryRouter initialEntries={["/settings"]}>
        <SkinProvider>
          <SettingsPage />
        </SkinProvider>
      </MemoryRouter>
    );

    const skinSelect = await screen.findByLabelText("Skin");
    fireEvent.change(skinSelect, { target: { value: "sleeve" } });

    const toggle = await screen.findByLabelText("Match the album sleeve");
    expect(toggle).toBeInTheDocument();
    expect(toggle).toBeChecked();

    fireEvent.click(toggle);
    expect(toggle).not.toBeChecked();

    await waitFor(
      () =>
        expect(updateUserSettings).toHaveBeenCalledWith({
          token: "token",
          changes: { match_album_sleeve: false },
        }),
      { timeout: 1000 }
    );
    expect(localStorage.getItem("audio-scrobbler-match-sleeve")).toBe("false");
  });

  it("renders Import Listening History in the Data tab and imports a prepped Spotify JSON", async () => {
    submitUnifiedImport.mockResolvedValue({
      status: "ok",
      source: "spotify",
      summary: { inserted: 1, skipped: 0, duplicate: 0 },
    });

    render(
      <MemoryRouter initialEntries={["/settings?tab=data"]}>
        <SkinProvider>
          <SettingsPage />
        </SkinProvider>
      </MemoryRouter>
    );

    expect(await screen.findByText("Import Listening History")).toBeInTheDocument();
    const input = screen.getByLabelText("Import history JSON");
    const entries = [
      {
        source: "Spotify",
        artist: "Foals",
        song: "Spanish Sahara",
        time: "2012-11-24T15:31:53Z",
      },
    ];
    const file = new File([JSON.stringify(entries)], "spotify_processed.json", {
      type: "application/json",
    });
    file.text = async () => JSON.stringify(entries);

    fireEvent.change(input, { target: { files: [file] } });

    await waitFor(() =>
      expect(submitUnifiedImport).toHaveBeenCalledWith(
        expect.objectContaining({
          token: "token",
          source: "spotify",
          entries,
        })
      )
    );
    expect(await screen.findByRole("status", { name: "Import Summary" })).toBeInTheDocument();
  });

  it("generates and revokes a Jukebox voice/phone shortcut token", async () => {
    generateJukeboxShortcutToken.mockResolvedValue({ token: "jbx_secret_demo_token" });
    revokeJukeboxShortcutToken.mockResolvedValue({ status: "revoked" });

    render(
      <MemoryRouter>
        <SettingsPage />
      </MemoryRouter>
    );

    const genBtn = await screen.findByRole("button", { name: "Generate shortcut token" });
    fireEvent.click(genBtn);

    expect(await screen.findByText("jbx_secret_demo_token")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Copy token" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Copy Server URL" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Copy URL" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Copy JSON" })).toBeInTheDocument();
    expect(screen.getByText(/Android Auto APK Server URL:/i)).toBeInTheDocument();
    const revokeBtn = screen.getByRole("button", { name: "Revoke token" });
    fireEvent.click(revokeBtn);

    await waitFor(() =>
      expect(revokeJukeboxShortcutToken).toHaveBeenCalledWith({ token: "token" })
    );
    expect(screen.queryByText("jbx_secret_demo_token")).not.toBeInTheDocument();
  });
});
