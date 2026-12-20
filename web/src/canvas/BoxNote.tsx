type Props = { count: number; onDelete: () => void };

export function BoxNote({ count, onDelete }: Props) {
  const one = count === 1;
  return (
    <div className="soon act" role="status">
      <span>
        This image has {count} {one ? "box" : "boxes"}. Segmentation projects keep only polygons, so delete {one ? "it" : "them"} before you label.
      </span>
      <button className="btn" onClick={onDelete}>Delete boxes</button>
    </div>
  );
}
