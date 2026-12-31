/** The tags of a comma separated line, without empty ones. */
export function tagsFromText(tagText: string): string[] {
  const tags = tagText.split(',').map((tag) => tag.trim())
  return tags.filter((tag) => tag !== '')
}
