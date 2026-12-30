// The title card that opens each half of the story, so the two parts are obvious.
export default function SectionSlide({ title, blurb }) {
  return (
    <>
      <h2 className="wrapped-part-title">{title}</h2>
      <p className="wrapped-line">{blurb}</p>
    </>
  );
}
