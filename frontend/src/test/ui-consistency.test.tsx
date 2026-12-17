import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Dialog, DialogContent, DialogTitle } from "@/components/ui/dialog";
import { XButton } from "@/components/x/Button";

describe("UI motion and icon consistency", () => {
  it("keeps XButton free of conflicting ghost hover and svg size utility overrides", () => {
    render(<XButton className="x-btn">Run scan</XButton>);
    const button = screen.getByRole("button", { name: "Run scan" });
    expect(button.className).toContain("x-control");
    expect(button.className).toContain("x-btn");
    expect(button.className).not.toContain("hover:bg-accent");
    expect(button.className).not.toContain("[&_svg]:size-4");
  });

  it("renders DialogContent without enter/exit animation classes when instant is set", () => {
    render(
      <Dialog open>
        <DialogContent instant className="x-palette" aria-describedby={undefined}>
          <DialogTitle>Command palette</DialogTitle>
          <p>Ready</p>
        </DialogContent>
      </Dialog>,
    );
    const dialog = screen.getByRole("dialog");
    expect(dialog.className).toContain("x-palette");
    expect(dialog.className).not.toContain("animate-in");
    expect(dialog.className).not.toContain("zoom-in-95");
  });
});
