export function buildSharedWrappedUrl(shareToken) {
  return `${window.location.origin}/wrapped/share/${encodeURIComponent(shareToken)}`;
}

export async function copyOrShareWrappedUrl(shareToken, year) {
  const url = buildSharedWrappedUrl(shareToken);
  if (navigator.share) {
    try {
      await navigator.share({ title: `My ${year} Wrapped`, url });
      return "Link shared";
    } catch (error) {
      if (error?.name === "AbortError") return "";
    }
  }
  if (navigator.clipboard?.writeText) {
    await navigator.clipboard.writeText(url);
    return "Link copied";
  }
  return url;
}
