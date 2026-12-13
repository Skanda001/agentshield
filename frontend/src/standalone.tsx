import {createRoot} from "react-dom/client"
import "./review.css"
import {PromptDemo} from "./components/PromptDemo"

createRoot(document.getElementById("root")!).render(<main className="review"><PromptDemo offline/></main>)
