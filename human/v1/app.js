// Optional joke only. No network, persistence, tracking, or access control.
document.querySelectorAll("button[data-choice]").forEach(button=>{
  button.addEventListener("click",()=>{
    document.querySelectorAll("[data-outcome]").forEach(p=>{
      p.hidden = p.dataset.outcome !== button.dataset.choice;
    });
  });
});
