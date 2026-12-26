import { useRef, useState, type DragEvent } from "react";
import { readDrop, toProject, type Project } from "../../lib/project";
import { toastError } from "../../lib/toast";

/** Handlers for an element that takes a dropped project folder or zip. */
export function useDropTarget(onProject: (project: Project) => void) {
  const [isOver, setOver] = useState(false);
  const depth = useRef(0); // entering a child also leaves its parent

  const take = async (items: DataTransferItemList) => {
    try {
      const files = await readDrop(items);
      if (files.length) onProject(toProject(files));
      else toastError("There was nothing to deploy in that folder.");
    } catch {
      toastError("Some files could not be read.");
    }
  };
  const handlers = {
    onDragEnter: (event: DragEvent) => {
      event.preventDefault();
      depth.current++;
      setOver(true);
    },
    onDragOver: (event: DragEvent) => event.preventDefault(),
    onDragLeave: () => {
      depth.current--;
      if (depth.current <= 0) setOver(false);
    },
    onDrop: (event: DragEvent) => {
      event.preventDefault();
      depth.current = 0;
      setOver(false);
      void take(event.dataTransfer.items);
    },
  };
  return { isOver, handlers };
}
