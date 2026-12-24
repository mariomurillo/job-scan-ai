import { render, screen } from "@testing-library/react";
import { SparklineChart } from "../LineageSparkline";

test("sparkline draws one point per value with title", () => {
  const { container } = render(<SparklineChart values={[48, 66, 79]} currentIndex={2} />);
  expect(screen.getAllByTestId("spark-point")).toHaveLength(3);
  expect(container.querySelector("title")?.textContent).toBe("48% \u2192 66% \u2192 79%");
  expect(container.querySelectorAll("[data-current]")).toHaveLength(1);
});
