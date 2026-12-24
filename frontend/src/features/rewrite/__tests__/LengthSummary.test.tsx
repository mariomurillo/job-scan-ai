import { render, screen } from "@testing-library/react";
import { lengthInfo, pagesInfo } from "../../../mocks/rewriteReportFixtures";
import LengthSummary from "../LengthSummary";

describe("LengthSummary", () => {
  it("shows words and estimated pages with the if-you-accept-all figure", () => {
    render(<LengthSummary length={lengthInfo()} pages={pagesInfo()} />);
    expect(screen.getByText(/Words: 1,240 → 1,240/)).toBeInTheDocument();
    expect(screen.getByText(/→ 980 if you accept all/)).toBeInTheDocument();
    expect(screen.getByText("(ideal 400–1,000)")).toBeInTheDocument();
    expect(screen.getByText(/Estimated pages: 3 → 3/)).toBeInTheDocument();
    expect(screen.getByText(/→ 2 if you accept all/)).toBeInTheDocument();
    expect(screen.getByText(/Estimate for A4/)).toBeInTheDocument();
    expect(screen.getByText(/Your uploaded file: 3 pages\./)).toBeInTheDocument();
  });

  it("shows only the final figure when nothing is pending", () => {
    render(<LengthSummary length={lengthInfo({ words_after_accepted: 980, status: "ok" })} pages={pagesInfo({ estimated_after_accepted: 2, source_pages: null, status: "in_range" })} />);
    expect(screen.getByText(/Words: 1,240 → 980/)).toBeInTheDocument();
    expect(screen.queryByText(/if you accept all/)).toBeNull();
    expect(screen.queryByText(/Your uploaded file/)).toBeNull();
  });

  it("hides the pages line when pages is null", () => {
    render(<LengthSummary length={lengthInfo()} pages={null} />);
    expect(screen.queryByText(/Estimated pages/)).toBeNull();
    expect(screen.getByText(/Words:/)).toBeInTheDocument();
  });

  it("renders nothing without data", () => {
    const { container } = render(<LengthSummary length={null} pages={null} />);
    expect(container).toBeEmptyDOMElement();
  });

  it.each([
    ["too_short_info", /Below the ideal range.*the form below/],
    ["too_long_unfixable", /nothing can be removed safely/],
    ["partly_fixed", /did not remove more/],
  ] as const)("explains %s honestly", (status, re) => {
    render(<LengthSummary length={lengthInfo({ status, words_after_all: 1240 })} pages={null} />);
    expect(screen.getByRole("status")).toHaveTextContent(re);
  });

  it("explains unfixable pages", () => {
    render(<LengthSummary length={null} pages={pagesInfo({ status: "too_long_unfixable" })} />);
    expect(screen.getByText(/We never remove whole jobs/)).toBeInTheDocument();
  });
});
